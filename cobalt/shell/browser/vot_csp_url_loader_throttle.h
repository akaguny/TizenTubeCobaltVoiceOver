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

#ifndef COBALT_SHELL_BROWSER_VOT_CSP_URL_LOADER_THROTTLE_H_
#define COBALT_SHELL_BROWSER_VOT_CSP_URL_LOADER_THROTTLE_H_

#include "services/network/public/cpp/resource_request.h"
#include "third_party/blink/public/common/loader/url_loader_throttle.h"

class GURL;

namespace content {

// Appends the hosts used by the injected Voice Over Translation userscript to
// the connect-src directive of YouTube document responses, before Blink
// parses and enforces the Content-Security-Policy. Everything outside of that
// small allowlist keeps being blocked.
class VotCspURLLoaderThrottle : public blink::URLLoaderThrottle {
 public:
  VotCspURLLoaderThrottle();
  ~VotCspURLLoaderThrottle() override;

  VotCspURLLoaderThrottle(const VotCspURLLoaderThrottle&) = delete;
  VotCspURLLoaderThrottle& operator=(const VotCspURLLoaderThrottle&) = delete;

  // Whether the throttle should be created for this request. Only frame
  // navigations can carry the document CSP that VOT needs to extend.
  static bool IsApplicableRequest(const network::ResourceRequest& request);

  // blink::URLLoaderThrottle overrides:
  void WillProcessResponse(const GURL& response_url,
                           network::mojom::URLResponseHead* response_head,
                           bool* defer) override;
};

}  // namespace content

#endif  // COBALT_SHELL_BROWSER_VOT_CSP_URL_LOADER_THROTTLE_H_
