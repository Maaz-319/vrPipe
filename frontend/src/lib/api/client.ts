import createClient, { type Client } from "openapi-fetch";

import { apiToken, apiUrl } from "@/lib/config";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type ReportEvent = Schemas["ReportEventEnvelope"];
export type Problem = Schemas["Problem"];

let client: Client<paths> | undefined;

export function api(): Client<paths> {
  if (!client) {
    client = createClient<paths>({ baseUrl: apiUrl() });
    client.use({
      onRequest({ request }) {
        request.headers.set("Authorization", `Bearer ${apiToken()}`);
        return request;
      },
    });
  }
  return client;
}
