import { z } from "zod";
import { SkillSortBy, SkillScopeFilter } from "../models/skill";

export const SkillListParamsSchema = z
  .object({
    page: z.number().default(0),
    per_page: z.number().default(20),
    filters: z.record(z.string(), z.unknown()).optional(),
    sort_by: z.nativeEnum(SkillSortBy).optional(),
    scope: z.nativeEnum(SkillScopeFilter).optional(),
    assistant_id: z.string().optional(),
  })
  .readonly();

export type SkillListParams = Partial<z.infer<typeof SkillListParamsSchema>>;

export const SkillVersionsListParamsSchema = z
  .object({
    page: z.number().default(0),
    per_page: z.number().optional(),
  })
  .strict()
  .readonly();

export type SkillVersionsListParams = Partial<z.infer<typeof SkillVersionsListParamsSchema>>;

// Shape checks for version history replies; fields required here match the Python models.
const versionHeader = {
  version_number: z.number(),
  created_date: z.string(),
  created_by: z.object({}).nullish(),
  change_notes: z.string().nullish(),
};

const companionFile = z.object({ path: z.string() });

const records = z.array(z.record(z.string(), z.unknown())).optional();

export const SkillVersionsListResponseSchema = z.object({
  versions: z.array(z.object({ ...versionHeader, has_no_categories: z.boolean().optional() })),
});

export const SkillVersionResponseSchema = z.object({
  ...versionHeader,
  name: z.string(),
  description: z.string(),
  content: z.string(),
  categories: z.array(z.string()).optional(),
  toolkits: records,
  mcp_servers: records,
  companion_files: z.array(companionFile).optional(),
  enabled_builtin_subagents: z.array(z.string()).optional(),
  unresolved_requirements: records,
});

export const SkillVersionCompareResponseSchema = z.object({
  version1: z.record(z.string(), z.unknown()),
  version2: z.record(z.string(), z.unknown()),
  differences: z.record(z.string(), z.unknown()),
});

export const SkillVersionCompanionFileResponseSchema = companionFile.extend({
  content: z.string(),
});
