import createClient, { type Client } from "openapi-fetch";

import { apiToken, apiUrl } from "@/lib/config";

import type { components, operations, paths } from "./schema";

export type Schemas = components["schemas"];
export type ReportEvent = Schemas["ReportEventEnvelope"];
export type EventKind = ReportEvent["kind"];
export type Problem = Schemas["Problem"];
export type ReportListItem = Schemas["ReportListItem"];
export type ReportList = Schemas["ReportListResponse"];
export type ReportDetail = Schemas["ReportDetailResponse"];
export type ReportStats = Schemas["ReportStatsResponse"];
export type Status = ReportListItem["status"];
export type Verdict = Schemas["VerdictDto"]["value"];
export type Severity = NonNullable<ReportListItem["severity"]>;
export type Confidence = Schemas["VerdictDto"]["confidence"];
export type Stage = Schemas["StagePayload"]["stage"];
export type ReportQuery = NonNullable<operations["listReports"]["parameters"]["query"]>;
export type ReportSort = NonNullable<ReportQuery["sort"]>;
export type AttemptSummary = Schemas["AttemptSummaryDto"];
export type AttemptOutcome = AttemptSummary["outcome"];
export type AttemptDetail = Schemas["AttemptDetailResponse"];
export type Calibrate = Schemas["CalibrateDto"];
export type TargetRun = Schemas["TargetRun"];
export type RunTarget = TargetRun["target"];
export type StepResult = Schemas["StepResult"];
export type Exchange = Schemas["ExchangeDto"];
export type ClaimCheck = Schemas["ClaimCheckDto"];
export type Validation = Schemas["ValidateDto"];
export type Repro = Schemas["ReproDto"];
export type EvidenceItem = Schemas["EvidenceItemDto"];
export type EvidenceIndex = ReportDetail["evidence_index"];
export type Claim = Schemas["Claim"];
export type Summary = Schemas["SummaryDto"];
export type Cvss = Schemas["CvssDto"];
export type CvssMetric = Schemas["CvssMetric"];
export type Rating = Cvss["rating"];
export type CodeLocation = Schemas["CodeLocationDto"];
export type Duplicate = Schemas["DuplicateDto"];
export type Related = Schemas["RelatedDto"];
export type Covered = Schemas["CoveredDto"];
export type MatchKind = Duplicate["match_kind"];
export type ReportFacts = Schemas["ReportFactsDto"];
export type Screening = Schemas["ScreeningDto"];
export type VerdictDetail = Schemas["VerdictDto"];
export type Decision = Schemas["DecisionDto"];
export type PullRequest = Schemas["PrDto"];
export type PrStatus = Schemas["PrStatusResponse"];
export type ReportError = Schemas["ErrorDto"];
export type Health = Schemas["HealthResponse"];
export type Settings = Schemas["SettingsResponse"];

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
