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

#ifndef COBALT_SHELL_BROWSER_VOT_NET_BRIDGE_H_
#define COBALT_SHELL_BROWSER_VOT_NET_BRIDGE_H_

#include <map>
#include <memory>
#include <optional>
#include <string>

#include "base/memory/raw_ptr.h"
#include "base/memory/scoped_refptr.h"
#include "base/memory/weak_ptr.h"
#include "base/values.h"
#include "components/js_injection/browser/web_message_host.h"
#include "components/js_injection/browser/web_message_host_factory.h"

namespace network {
class SharedURLLoaderFactory;
class SimpleURLLoader;
}  // namespace network

namespace content {

class WebContents;

// Browser-side implementation of the `votNet` JS object. The injected VOT
// userscript uses it as a GM_xmlhttpRequest replacement so that requests to
// the voice-over backends do not go through the renderer's CORS checks.
class VotNetHost : public js_injection::WebMessageHost {
 public:
  VotNetHost(WebContents* web_contents,
             js_injection::WebMessageReplyProxy* proxy);
  VotNetHost(const VotNetHost&) = delete;
  VotNetHost& operator=(const VotNetHost&) = delete;
  ~VotNetHost() override;

  // js_injection::WebMessageHost:
  void OnPostMessage(
      std::unique_ptr<js_injection::WebMessage> message) override;

 private:
  void StartRequest(int id,
                    const std::string& method,
                    const std::string& url_string,
                    const base::Value::Dict* headers,
                    const std::string* body,
                    const std::string* body_base64,
                    bool want_base64,
                    int timeout_ms);
  void OnDownloadComplete(int id,
                          bool want_base64,
                          std::optional<std::string> response_body);

  void SendError(int id, const std::string& error);
  void SendReply(base::Value::Dict reply);

  const raw_ptr<WebContents> web_contents_;
  const raw_ptr<js_injection::WebMessageReplyProxy> proxy_;
  scoped_refptr<network::SharedURLLoaderFactory> url_loader_factory_;
  std::map<int, std::unique_ptr<network::SimpleURLLoader>> loaders_;
  base::WeakPtrFactory<VotNetHost> weak_factory_{this};
};

class VotNetHostFactory : public js_injection::WebMessageHostFactory {
 public:
  explicit VotNetHostFactory(WebContents* web_contents);
  VotNetHostFactory(const VotNetHostFactory&) = delete;
  VotNetHostFactory& operator=(const VotNetHostFactory&) = delete;
  ~VotNetHostFactory() override;

  // js_injection::WebMessageHostFactory:
  std::unique_ptr<js_injection::WebMessageHost> CreateHost(
      const std::string& top_level_origin_string,
      const std::string& origin_string,
      bool is_main_frame,
      js_injection::WebMessageReplyProxy* proxy) override;

 private:
  const raw_ptr<WebContents> web_contents_;
};

}  // namespace content

#endif  // COBALT_SHELL_BROWSER_VOT_NET_BRIDGE_H_
