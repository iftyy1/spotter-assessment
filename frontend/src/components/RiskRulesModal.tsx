import { X } from "lucide-react";

interface RiskRulesModalProps {
  open: boolean;
  onClose: () => void;
}

export function RiskRulesModal({ open, onClose }: RiskRulesModalProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="w-full max-w-xl rounded-xl border border-zinc-800 bg-[#09090B] p-5 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-zinc-100">
              Weather Risk &amp; Load Rules
            </h2>
            <p className="text-xs text-zinc-500">
              Checkpoint classification thresholds and route ranking priority
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-md p-1.5 text-zinc-500 transition hover:bg-zinc-900 hover:text-zinc-200"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="overflow-x-auto rounded-lg border border-zinc-800">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-zinc-800 bg-zinc-900/80 text-zinc-400">
              <tr>
                <th className="px-3 py-2 font-medium">Condition</th>
                <th className="px-3 py-2 font-medium text-emerald-400">Low</th>
                <th className="px-3 py-2 font-medium text-yellow-400">Moderate</th>
                <th className="px-3 py-2 font-medium text-orange-400">High</th>
                <th className="px-3 py-2 font-medium text-red-400">Severe</th>
                <th className="px-3 py-2 font-medium text-fuchsia-400">No Travel</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/80 font-mono-num text-zinc-200">
              <tr>
                <td className="px-3 py-2 font-sans font-medium text-zinc-100">Wind</td>
                <td className="px-3 py-2">&lt;25 mph</td>
                <td className="px-3 py-2">25–34</td>
                <td className="px-3 py-2">35–44</td>
                <td className="px-3 py-2">45–54</td>
                <td className="px-3 py-2">&ge;55 mph</td>
              </tr>
              <tr>
                <td className="px-3 py-2 font-sans font-medium text-zinc-100">Rain</td>
                <td className="px-3 py-2">&lt;0.10 in/h</td>
                <td className="px-3 py-2">0.10–0.25</td>
                <td className="px-3 py-2">0.25–0.50</td>
                <td className="px-3 py-2">0.50–1.00</td>
                <td className="px-3 py-2">&gt;1.00</td>
              </tr>
              <tr>
                <td className="px-3 py-2 font-sans font-medium text-zinc-100">Snow</td>
                <td className="px-3 py-2">&lt;0.5 in/h</td>
                <td className="px-3 py-2">0.5–1.0</td>
                <td className="px-3 py-2">1.0–2.0</td>
                <td className="px-3 py-2">2.0–3.0</td>
                <td className="px-3 py-2">&gt;3.0</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <div className="rounded-lg border border-zinc-800/90 bg-zinc-900/40 p-3.5">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
              Load Weight Escalations
            </div>
            <ul className="space-y-1.5 text-xs text-zinc-300">
              <li>
                <span className="font-mono-num text-zinc-100">&ge;55 mph</span> &rarr;{" "}
                <span className="font-medium text-fuchsia-300">No Travel</span> (any load)
              </li>
              <li>
                <span className="font-mono-num text-zinc-100">45–54 mph</span> + &gt;30,000 lb &rarr;{" "}
                <span className="font-medium text-fuchsia-300">No Travel</span>
              </li>
              <li>
                <span className="font-mono-num text-zinc-100">35–44 mph</span> + &gt;40,000 lb &rarr;{" "}
                <span className="font-medium text-red-400">Severe</span>
              </li>
            </ul>
          </div>

          <div className="rounded-lg border border-zinc-800/90 bg-zinc-900/40 p-3.5">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
              Recommendation Priority
            </div>
            <ol className="space-y-1 text-xs text-zinc-300">
              <li>1. Fewest No Travel / Severe miles</li>
              <li>2. Fewest High-risk miles</li>
              <li>3. Lowest distance-weighted avg risk</li>
              <li>4. Shortest total travel time</li>
            </ol>
          </div>
        </div>
      </div>
    </div>
  );
}
