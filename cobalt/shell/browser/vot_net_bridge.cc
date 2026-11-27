// Copyright 2025 The Cobalt Authors. All Rights Reserved.
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

#include "cobalt/shell/browser/vot_net_bridge.h"

#include <algorithm>
#include <optional>
#include <string>
#include <string_view>
#include <utility>

#include "base/base64.h"
#include "base/functional/bind.h"
#include "base/json/json_reader.h"
#include "base/json/json_writer.h"
#include "base/memory/raw_ptr.h"
#include "base/strings/string_number_conversions.h"
#include "base/strings/string_util.h"
#include "base/strings/utf_string_conversions.h"
#include "base/time/time.h"
#include "components/js_injection/browser/web_message.h"
#include "components/js_injection/browser/web_message_host.h"
#include "components/js_injection/browser/web_message_host_factory.h"
#include "components/js_injection/browser/web_message_reply_proxy.h"
#include "content/public/browser/browser_context.h"
#include "content/public/browser/storage_partition.h"
#include "content/public/browser/web_contents.h"
#include "net/base/net_errors.h"
#include "net/cookies/site_for_cookies.h"
#include "net/http/http_response_headers.h"
#include "net/traffic_annotation/network_traffic_annotation.h"
#include "services/network/public/cpp/resource_request.h"
#include "services/network/public/cpp/shared_url_loader_factory.h"
#include "services/network/public/cpp/simple_url_loader.h"
#include "services/network/public/mojom/url_response_head.mojom.h"
#include "url/gurl.h"

namespace content {
namespace {

// Only these voice-over backends may be reached through the bridge. Matching
// is done on a label boundary: "eviltoil.cc" is not "toil.cc".
bool IsHostOrSubdomainOf(const std::string& host, std::string_view domain) {
  return host == domain || base::EndsWith(host, "." + std::string(domain));
}

bool IsAllowedHost(const std::string& host) {
  static constexpr std::string_view kAllowedHosts[] = {
      "api.browser.yandex.ru", "raw.githubusercontent.com",
      "cloudflare-dns.com",    "toil.cc",
      "vtrans.eu.cc",          "eu.cc",
  };
  for (std::string_view allowed : kAllowedHosts) {
    if (IsHostOrSubdomainOf(host, allowed)) {
      return true;
    }
  }
  return false;
}

bool IsHopByHopHeader(const std::string& lower_name) {
  return lower_name == "connection" || lower_name == "content-length" ||
         lower_name == "host" || lower_name == "origin" ||
         lower_name == "referer" || lower_name == "accept-encoding" ||
         lower_name == "keep-alive" || lower_name == "transfer-encoding" ||
         lower_name == "upgrade";
}

// The API responses are small; avoid unbounded downloads.
constexpr size_t kMaxBodySize = 16 * 1024 * 1024;
constexpr int kDefaultTimeoutMs = 30000;
constexpr int kMaxTimeoutMs = 120000;

}  // namespace

VotNetHost::VotNetHost(WebContents* web_contents,
                       js_injection::WebMessageReplyProxy* proxy)
    : web_contents_(web_contents), proxy_(proxy) {
  auto* storage_partition =
      web_contents_->GetBrowserContext()->GetDefaultStoragePartition();
  if (storage_partition) {
    url_loader_factory_ =
        storage_partition->GetURLLoaderFactoryForBrowserProcess();
  }
}

VotNetHost::~VotNetHost() = default;

void VotNetHost::OnPostMessage(
    std::unique_ptr<js_injection::WebMessage> message) {
  auto* utf16 = std::get_if<std::u16string>(&message->message);
  if (!utf16) {
    SendError(0, "unsupported message type");
    return;
  }

  std::optional<base::Value::Dict> request =
      base::JSONReader::ReadDict(base::UTF16ToUTF8(*utf16),
                                 base::JSON_PARSE_RFC);
  if (!request) {
    SendError(0, "invalid json");
    return;
  }

  std::optional<int> id = request->FindInt("id");
  if (!id.has_value()) {
    return;
  }

  const std::string* method = request->FindString("method");
  const std::string* url = request->FindString("url");
  if (!url) {
    SendError(*id, "missing url");
    return;
  }

  const base::Value::Dict* headers = request->FindDict("headers");
  const std::string* body = request->FindString("body");
  const std::string* body_base64 = request->FindString("bodyBase64");
  bool want_base64 = request->FindBool("wantBase64").value_or(false);
  int timeout_ms = request->FindInt("timeoutMs").value_or(kDefaultTimeoutMs);
  timeout_ms = std::clamp(timeout_ms, 1000, kMaxTimeoutMs);

  StartRequest(*id, method ? *method : "GET", *url, headers, body, body_base64,
               want_base64, timeout_ms);
}

void VotNetHost::StartRequest(int id,
                              const std::string& method,
                              const std::string& url_string,
                              const base::Value::Dict* headers,
                              const std::string* body,
                              const std::string* body_base64,
                              bool want_base64,
                              int timeout_ms) {
  GURL url(url_string);
  if (!url.is_valid()) {
    SendError(id, "invalid url");
    return;
  }
  if (!url.SchemeIs("https")) {
    SendError(id, "only https is allowed");
    return;
  }
  if (!IsAllowedHost(url.host())) {
    SendError(id, "host not allowed");
    return;
  }
  if (!url_loader_factory_) {
    SendError(id, "network unavailable");
    return;
  }

  auto resource_request = std::make_unique<network::ResourceRequest>();
  resource_request->url = url;
  resource_request->method = base::ToUpperASCII(method);
  resource_request->site_for_cookies = net::SiteForCookies::FromUrl(url);

  std::string content_type = "text/plain;charset=UTF-8";
  if (headers) {
    for (const auto [key, value] : *headers) {
      if (!value.is_string()) {
        continue;
      }
      const std::string lower_name = base::ToLowerASCII(key);
      if (IsHopByHopHeader(lower_name)) {
        continue;
      }
      if (lower_name == "content-type") {
        content_type = value.GetString();
      }
      resource_request->headers.SetHeader(key, value.GetString());
    }
  }

  net::NetworkTrafficAnnotationTag traffic_annotation =
      net::DefineNetworkTrafficAnnotation("vot_net_bridge", R"(
        semantics {
          sender: "Voice Over Translation userscript"
          description:
            "The injected VOT userscript calls third-party voice-over "
            "backends through this browser-side bridge."
          trigger: "The user enables voice-over on a YouTube video."
          data: "The video translation API request and its response."
          destination: OTHER
        }
        policy {
          cookies_allowed: NO
          setting:
            "This feature is only active in the TizenTube VOT build on "
            "Android TV."
        })");

  std::optional<std::string> decoded_body;
  if (body_base64) {
    std::string decoded;
    if (!base::Base64Decode(*body_base64, &decoded)) {
      SendError(id, "invalid bodyBase64");
      return;
    }
    decoded_body = std::move(decoded);
  }

  auto loader = network::SimpleURLLoader::Create(std::move(resource_request),
                                                 traffic_annotation);
  // Non-2xx responses are still useful to the caller (VOT inspects status).
  loader->SetAllowHttpErrorResults(true);
  loader->SetTimeoutDuration(base::Milliseconds(timeout_ms));
  const std::string* upload_body =
      decoded_body ? &decoded_body.value() : body;
  if (upload_body && !upload_body->empty()) {
    loader->AttachStringForUpload(*upload_body, content_type);
  }

  network::SimpleURLLoader* loader_ptr = loader.get();
  loaders_[id] = std::move(loader);
  loader_ptr->DownloadToString(
      url_loader_factory_.get(),
      base::BindOnce(&VotNetHost::OnDownloadComplete,
                     weak_factory_.GetWeakPtr(), id, want_base64),
      kMaxBodySize);
}

void VotNetHost::OnDownloadComplete(
    int id,
    bool want_base64,
    std::optional<std::string> response_body) {
  auto it = loaders_.find(id);
  if (it == loaders_.end()) {
    return;
  }

  network::SimpleURLLoader* loader = it->second.get();
  const int net_error = loader->NetError();
  const network::mojom::URLResponseHead* response_info =
      loader->ResponseInfo();

  if (!response_body.has_value()) {
    base::Value::Dict reply;
    reply.Set("id", id);
    reply.Set("error", net_error == net::ERR_TIMED_OUT
                           ? "timeout"
                           : net::ErrorToString(net_error));
    loaders_.erase(it);
    SendReply(std::move(reply));
    return;
  }

  int status = 200;
  std::string status_text;
  std::string response_headers;
  if (response_info && response_info->headers) {
    status = response_info->headers->response_code();
    status_text = response_info->headers->GetStatusText();
    size_t iterator = 0;
    std::string name;
    std::string value;
    while (response_info->headers->EnumerateHeaderLines(&iterator, &name,
                                                        &value)) {
      response_headers += name + ": " + value + "\r\n";
    }
  }

  base::Value::Dict reply;
  reply.Set("id", id);
  reply.Set("status", status);
  reply.Set("statusText", status_text);
  reply.Set("responseHeaders", response_headers);
  if (want_base64) {
    reply.Set("responseBase64", base::Base64Encode(*response_body));
  }
  if (base::IsStringUTF8(*response_body)) {
    reply.Set("responseText", *response_body);
  } else {
    reply.Set("responseText", std::string());
    if (!want_base64) {
      reply.Set("responseBase64", base::Base64Encode(*response_body));
    }
  }

  loaders_.erase(it);
  SendReply(std::move(reply));
}

void VotNetHost::SendError(int id, const std::string& error) {
  base::Value::Dict reply;
  reply.Set("id", id);
  reply.Set("error", error);
  SendReply(std::move(reply));
}

void VotNetHost::SendReply(base::Value::Dict reply) {
  std::string json;
  if (!base::JSONWriter::Write(base::Value(std::move(reply)), &json)) {
    return;
  }
  proxy_->PostWebMessage(blink::WebMessagePayload(base::UTF8ToUTF16(json)));
}

VotNetHostFactory::VotNetHostFactory(WebContents* web_contents)
    : web_contents_(web_contents) {}

VotNetHostFactory::~VotNetHostFactory() = default;

std::unique_ptr<js_injection::WebMessageHost> VotNetHostFactory::CreateHost(
    const std::string& top_level_origin_string,
    const std::string& origin_string,
    bool is_main_frame,
    js_injection::WebMessageReplyProxy* proxy) {
  return std::make_unique<VotNetHost>(web_contents_, proxy);
}

}  // namespace content
