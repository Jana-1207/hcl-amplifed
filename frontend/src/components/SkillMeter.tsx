/**
 * Proficiency meter: where the learner is, where the goal needs them to be,
 * and where the number came from.
 */

import { useState } from "react";
import type { Evidence } from "../api/types";
import { IconChevronDown } from "./icons";
import { Badge, StatusBadge } from "./ui";

export interface SkillMeterProps {
  name: string;
  current: number;
  target?: number | null;
  status?: string | null;
  category?: string;
  selfReported?: number | null;
  assessed?: number | null;
  confidence?: number;
  evidence?: Evidence[];
  isRevision?: boolean;
  compact?: boolean;
  right?: React.ReactNode;
}

const EVIDENCE_LABEL: Record<string, string> = {
  self_report: "Self-reported",
  assessment: "Assessment",
  completion: "Completed resource",
  statement: "Told the assistant",
  inferred: "Inferred from the skill graph",
  adjusted: "Adjusted by the system",
};

export function SkillMeter({
  name,
  current,
  target,
  status,
  category,
  selfReported,
  assessed,
  confidence,
  evidence = [],
  isRevision,
  compact,
  right,
}: SkillMeterProps) {
  const [open, setOpen] = useState(false);
  const hasDetail = evidence.length > 0 || assessed != null || selfReported != null;
  const pct = Math.max(0, Math.min(100, current));
  const targetPct = target ? Math.max(0, Math.min(100, target)) : null;
  const meets = targetPct !== null && pct >= targetPct;

  return (
    <div className={compact ? "py-2" : "py-3"}>
      <div className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <span className="truncate text-sm font-medium text-slate-900">{name}</span>
          {isRevision ? <Badge tone="amber">Revision</Badge> : null}
          {!compact && category ? (
            <span className="hidden text-xs text-slate-400 sm:inline">{category}</span>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {right}
          {status ? <StatusBadge status={status} /> : null}
          <span className="tabular w-20 text-right text-sm text-slate-600">
            {Math.round(pct)}%
            {targetPct !== null ? (
              <span className="text-slate-400"> / {Math.round(targetPct)}%</span>
            ) : null}
          </span>
        </div>
      </div>

      <div className="relative mt-2">
        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className={`h-2 rounded-full transition-[width] duration-500 ${
              meets ? "bg-emerald-600" : "bg-brand-600"
            }`}
            style={{ width: `${pct}%` }}
          />
        </div>
        {targetPct !== null ? (
          <div
            className="absolute -top-0.5 h-3 w-0.5 rounded-full bg-slate-400"
            style={{ left: `calc(${targetPct}% - 1px)` }}
            title={`Target for your goal: ${Math.round(targetPct)}%`}
          />
        ) : null}
      </div>

      {hasDetail && !compact ? (
        <>
          <button
            onClick={() => setOpen((value) => !value)}
            className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-slate-500 transition-colors hover:text-slate-800"
            aria-expanded={open}
          >
            <IconChevronDown
              className={`h-3 w-3 transition-transform ${open ? "rotate-180" : ""}`}
            />
            How we know
          </button>
          {open ? (
            <div className="animate-in mt-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5">
              <dl className="grid grid-cols-3 gap-3 text-xs">
                <div>
                  <dt className="text-slate-500">Self-reported</dt>
                  <dd className="tabular mt-0.5 font-medium text-slate-800">
                    {selfReported != null ? `${Math.round(selfReported)}%` : "-"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Assessed</dt>
                  <dd className="tabular mt-0.5 font-medium text-slate-800">
                    {assessed != null ? `${Math.round(assessed)}%` : "Not tested"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Confidence</dt>
                  <dd className="tabular mt-0.5 font-medium text-slate-800">
                    {confidence != null ? `${Math.round(confidence * 100)}%` : "-"}
                  </dd>
                </div>
              </dl>
              {evidence.length ? (
                <ul className="mt-2.5 space-y-1 border-t border-slate-200 pt-2.5">
                  {evidence
                    .slice(-4)
                    .reverse()
                    .map((item, index) => (
                      <li key={index} className="text-xs text-slate-600">
                        <span className="font-medium text-slate-700">
                          {EVIDENCE_LABEL[item.type] ?? item.type}:
                        </span>{" "}
                        {item.detail}
                      </li>
                    ))}
                </ul>
              ) : null}
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
