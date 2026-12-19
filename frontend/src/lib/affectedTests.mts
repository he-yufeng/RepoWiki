export interface AffectedTestsForm {
  mode: "files" | "diff";
  filesText: string;
  refspec: string;
  depth: string;
  explain: boolean;
}

export interface AffectedTestsPayload {
  files?: string[];
  refspec?: string;
  depth?: number;
  explain: boolean;
}

export function splitAffectedFiles(text: string): string[] {
  const files: string[] = [];
  const seen = new Set<string>();
  for (const part of text.split(/[\n,]+/)) {
    const value = part.trim();
    if (value && !seen.has(value)) {
      seen.add(value);
      files.push(value);
    }
  }
  return files;
}

export function affectedTestsPayload(form: AffectedTestsForm): AffectedTestsPayload {
  const payload: AffectedTestsPayload = { explain: form.explain };
  if (form.mode === "diff") {
    const refspec = form.refspec.trim();
    if (refspec) payload.refspec = refspec;
  } else {
    const files = splitAffectedFiles(form.filesText);
    if (files.length) payload.files = files;
  }
  const depth = Number(form.depth.trim());
  if (form.depth.trim() && Number.isInteger(depth) && depth >= 1) payload.depth = depth;
  return payload;
}
