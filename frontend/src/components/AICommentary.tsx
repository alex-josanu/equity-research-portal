import type { AICommentary as AICommentaryType } from "@/lib/api";

interface AICommentaryProps {
  commentary: AICommentaryType;
}

export function AICommentary({ commentary }: AICommentaryProps) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section className="tear-sheet-section rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] p-5">
          <h2 className="border-b border-[#E2E8F0] pb-2 text-xs font-semibold uppercase tracking-wider text-[#0F172A]">
            Investment Thesis
          </h2>
          <ul className="mt-3 space-y-2.5 text-sm leading-relaxed text-[#334155]">
            {commentary.investment_thesis.map((bullet, idx) => (
              <li key={idx} className="flex gap-2.5">
                <span className="mt-1 font-mono text-xs font-semibold text-[#64748B]">
                  0{idx + 1}
                </span>
                <span>{bullet}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="tear-sheet-section rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] p-5">
          <h2 className="border-b border-[#E2E8F0] pb-2 text-xs font-semibold uppercase tracking-wider text-[#0F172A]">
            Economic Moat
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-[#334155]">
            {commentary.economic_moat}
          </p>

          <h3 className="mt-5 border-b border-[#E2E8F0] pb-2 text-xs font-semibold uppercase tracking-wider text-[#0F172A]">
            Key Catalysts
          </h3>
          <ul className="mt-3 space-y-1.5 text-sm text-[#334155]">
            {commentary.key_catalysts.map((catalyst, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#0F172A]" />
                <span>{catalyst}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="tear-sheet-section rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] p-5">
        <h2 className="border-b border-[#E2E8F0] pb-2 text-xs font-semibold uppercase tracking-wider text-[#0F172A]">
          Key Risks &amp; Mitigants
        </h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-[#CBD5E1] text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                <th className="w-1/2 py-2 pr-4">Risk Factor</th>
                <th className="w-1/2 py-2 pl-4">Mitigant</th>
              </tr>
            </thead>
            <tbody>
              {commentary.risks_and_mitigants.map((item, idx) => (
                <tr key={idx} className="border-t border-[#F1F5F9] align-top">
                  <td className="py-2.5 pr-4 text-[#0F172A]">{item.risk}</td>
                  <td className="py-2.5 pl-4 text-[#475569]">{item.mitigant}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
