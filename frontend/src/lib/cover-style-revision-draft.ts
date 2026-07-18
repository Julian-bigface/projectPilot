import type { CoverStyleRevisionRead } from "@/types/content-factory"

/** 从 revision 详情构建与 dirty diff 对齐的 draft 字段 */
export function revisionDraftFromRead(
  rev: CoverStyleRevisionRead
): Pick<
  CoverStyleRevisionRead,
  | "prompt_prefix"
  | "prompt_template"
  | "negative_prompt"
  | "style_report"
  | "design_analysis"
  | "color_tokens"
  | "font_tokens"
> {
  return {
    prompt_prefix: rev.prompt_prefix,
    prompt_template: rev.prompt_template,
    negative_prompt: rev.negative_prompt,
    style_report: rev.style_report ?? undefined,
    design_analysis: rev.design_analysis ?? undefined,
    color_tokens: rev.color_tokens,
    font_tokens: rev.font_tokens,
  }
}
