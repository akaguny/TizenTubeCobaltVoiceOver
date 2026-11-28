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

#include "cobalt/shell/browser/vot_csp_url_loader_throttle.h"

#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "base/strings/string_split.h"
#include "base/strings/string_util.h"
#include "net/http/http_response_headers.h"
#include "services/network/public/cpp/content_security_policy/content_security_policy.h"
#include "services/network/public/cpp/resource_request.h"
#include "services/network/public/mojom/url_response_head.mojom.h"
#include "url/gurl.h"

namespace content {
namespace {

// Hosts the injected Voice Over Translation userscript needs to reach. Keep
// this list in sync with the fetch targets in tools/vot/vot_upstream.body.js.
// ingest.nirel.cc (telemetry) is intentionally not allowed.
constexpr std::string_view kExtraConnectSources =
    " https://api.browser.yandex.ru https://raw.githubusercontent.com"
    " https://cloudflare-dns.com https://*.toil.cc https://*.vtrans.eu.cc"
    " https://*.eu.cc"
    // VOT's AudioPlayer fetches the translated mp3 itself (blob → <audio>);
    // a fetch to the S3/MDS host is a connect-src request, not media-src.
    " https://*.yandex.net https://*.yandex.ru";

// Yandex returns the translated audio as an mp3 on S3/MDS storage. The TV
// page CSP only allows YouTube/Google media hosts, so the <audio> element is
// refused with a media-src violation and VOT reports "no supported source".
constexpr std::string_view kExtraMediaSources =
    " https://*.yandex.net https://*.yandex.ru";

// VOT downloads the source audio through an embedded YouTube player
// (web_mse_proxy). Cobalt's h5vcc-location-src on the TV page only allows
// /tv paths, so the /embed iframe is refused before it can start.
constexpr std::string_view kExtraLocationSources =
    " https://www.youtube.com/embed https://www.youtube.com/embed/";

bool IsYouTubeDocumentHost(const GURL& url) {
  const std::string_view host = url.host_piece();
  return host == "youtube.com" || base::EndsWith(host, ".youtube.com") ||
         host == "youtube-nocookie.com" ||
         base::EndsWith(host, ".youtube-nocookie.com") ||
         host == "youtubekids.com" ||
         base::EndsWith(host, ".youtubekids.com");
}

std::string_view DirectiveName(std::string_view directive) {
  std::string_view trimmed =
      base::TrimWhitespaceASCII(directive, base::TRIM_ALL);
  const size_t name_end = trimmed.find_first_of(" \t");
  return name_end == std::string_view::npos ? trimmed
                                            : trimmed.substr(0, name_end);
}

// Appends the allowlists to the first connect-src and h5vcc-location-src
// directives of a single CSP policy. When connect-src is absent, a connect-src
// directive mirroring the policy's default-src is created so that the existing
// restrictions keep applying. A policy that specifies neither directive does
// not restrict connections at all, so it is left untouched: adding connect-src
// there would make it stricter and break the page.
std::string AddSourcesToPolicy(std::string_view policy) {
  const std::vector<std::string_view> directives = base::SplitStringPiece(
      policy, ";", base::TRIM_WHITESPACE, base::SPLIT_WANT_NONEMPTY);

  bool has_default_src = false;
  std::string default_src_value;
  for (std::string_view directive : directives) {
    const std::string_view name = DirectiveName(directive);
    if (base::EqualsCaseInsensitiveASCII(name, "default-src")) {
      has_default_src = true;
      std::string_view trimmed =
          base::TrimWhitespaceASCII(directive, base::TRIM_ALL);
      default_src_value = std::string(base::TrimWhitespaceASCII(
          trimmed.substr(name.size()), base::TRIM_ALL));
    }
  }

  std::vector<std::string> result;
  result.reserve(directives.size() + 1);
  bool extended = false;
  bool extended_location = false;
  bool extended_media = false;
  for (std::string_view directive : directives) {
    result.emplace_back(directive);
    const std::string_view name = DirectiveName(directive);
    if (!extended && base::EqualsCaseInsensitiveASCII(name, "connect-src")) {
      result.back().append(kExtraConnectSources);
      extended = true;
    } else if (!extended_location &&
               base::EqualsCaseInsensitiveASCII(name, "h5vcc-location-src")) {
      result.back().append(kExtraLocationSources);
      extended_location = true;
    } else if (!extended_media &&
               base::EqualsCaseInsensitiveASCII(name, "media-src")) {
      // Only extend an existing media-src: when it is absent the policy falls
      // back to default-src, and adding a directive would make it stricter.
      result.back().append(kExtraMediaSources);
      extended_media = true;
    }
  }

  if (!extended) {
    if (!has_default_src) {
      return std::string(policy);
    }
    std::string new_directive = "connect-src";
    if (!default_src_value.empty()) {
      new_directive.append(" ");
      new_directive.append(default_src_value);
    }
    new_directive.append(kExtraConnectSources);
    result.push_back(std::move(new_directive));
  }

  return base::JoinString(result, ";");
}

std::string AddSourcesToHeader(std::string_view header_value) {
  std::vector<std::string> policies;
  for (std::string_view policy :
       base::SplitStringPiece(header_value, ",", base::TRIM_WHITESPACE,
                              base::SPLIT_WANT_NONEMPTY)) {
    policies.push_back(AddSourcesToPolicy(policy));
  }
  return base::JoinString(policies, ", ");
}

}  // namespace

VotCspURLLoaderThrottle::VotCspURLLoaderThrottle() = default;

VotCspURLLoaderThrottle::~VotCspURLLoaderThrottle() = default;

// static
bool VotCspURLLoaderThrottle::IsApplicableRequest(
    const network::ResourceRequest& request) {
  if (request.is_outermost_main_frame) {
    return true;
  }
  switch (request.destination) {
    case network::mojom::RequestDestination::kDocument:
    case network::mojom::RequestDestination::kFrame:
    case network::mojom::RequestDestination::kIframe:
    case network::mojom::RequestDestination::kEmbed:
    case network::mojom::RequestDestination::kObject:
    case network::mojom::RequestDestination::kFencedframe:
      return true;
    default:
      return false;
  }
}

void VotCspURLLoaderThrottle::WillProcessResponse(
    const GURL& response_url,
    network::mojom::URLResponseHead* response_head,
    bool* defer) {
  if (!response_head || !response_head->headers ||
      !response_head->headers->HasHeader("Content-Security-Policy") ||
      !IsYouTubeDocumentHost(response_url)) {
    return;
  }

  std::vector<std::string> policies;
  size_t iter = 0;
  while (std::optional<std::string_view> value =
             response_head->headers->EnumerateHeader(
                 &iter, "Content-Security-Policy")) {
    policies.push_back(AddSourcesToHeader(*value));
  }

  response_head->headers->RemoveHeader("Content-Security-Policy");
  for (const std::string& policy : policies) {
    response_head->headers->AddHeader("Content-Security-Policy", policy);
  }

  // Blink enforces the CSP parsed by the network service, not the raw header
  // text, so the parsed policies have to be rebuilt from the modified
  // headers. Using the same parser keeps the debug-build consistency check
  // (NavigationURLLoaderImpl::CheckParsedHeadersEquals) happy.
  if (response_head->parsed_headers) {
    response_head->parsed_headers->content_security_policy.clear();
    network::AddContentSecurityPolicyFromHeaders(
        *response_head->headers, response_url,
        &response_head->parsed_headers->content_security_policy);
  }
}

}  // namespace content
