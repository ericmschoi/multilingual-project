import type { components } from "./schema";

type Schemas = components["schemas"];

export type Accent = Schemas["Accent"];
export type Candidate = Schemas["CandidateDetail"];
export type Download = Schemas["Download"];
export type FitScore = Schemas["FitScore"];
export type Job = Schemas["Job"];
export type Lang = Schemas["Lang"];
export type LanguageState = Schemas["LanguageState"];
export type Limits = Schemas["Limits"];
export type Metrics = Schemas["SegmentMetrics"];
export type Profile = Schemas["Profile"];
export type Project = Schemas["Project"];
export type Prosody = Schemas["ProsodyMap"];
export type Report = Schemas["LanguageReport"];
export type Segment = Schemas["SegmentDetail"];
export type SegmentEdit = Schemas["SegmentEdit"];
export type SegmentReport = Schemas["SegmentReport"];
export type Word = Schemas["Word"];
