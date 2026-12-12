import { experimentLabel, type ExperimentResult, type LatestEval } from "./metrics";

export function RunDetails({ latest }: { latest: LatestEval }) {
  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="overflow-x-auto rounded-lg border border-border">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-border text-muted-foreground">
              <th className="px-4 py-2.5 text-left font-normal">Experiment</th>
              <th className="px-4 py-2.5 text-right font-normal">Run</th>
              <th className="px-4 py-2.5 text-right font-normal">Complete</th>
              <th className="px-4 py-2.5 text-right font-normal">Infra errors</th>
              <th className="px-4 py-2.5 text-right font-normal">Failed</th>
              <th className="px-4 py-2.5 text-left font-normal">Ran by</th>
            </tr>
          </thead>
          <tbody>
            {latest.experiments.flatMap((experiment: ExperimentResult) =>
              experiment.runs.map((run, index) => (
                <tr key={`${experiment.key}-${run.run}`} className="border-t border-border/50">
                  <td className="px-4 py-2">{index === 0 ? experimentLabel(experiment.key) : ""}</td>
                  <td className="tabular px-4 py-2 text-right">{run.run}</td>
                  <td className="tabular px-4 py-2 text-right">{run.complete}</td>
                  <td className={`tabular px-4 py-2 text-right ${run.infra_errors > 0 ? "text-caution" : ""}`}>
                    {run.infra_errors}
                  </td>
                  <td className={`tabular px-4 py-2 text-right ${run.failed > 0 ? "text-fault" : ""}`}>{run.failed}</td>
                  <td className="px-4 py-2 text-muted-foreground">{run.ran_by.join(", ")}</td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
      <dl className="flex flex-col gap-3 text-sm">
        {latest.env && (
          <>
            {Object.entries(latest.env.models).map(([tier, model]) => (
              <div key={tier} className="flex flex-col">
                <dt className="text-xs text-muted-foreground">{tier} model</dt>
                <dd className="font-mono text-[0.8125rem] break-all">{model}</dd>
              </div>
            ))}
            <div className="flex flex-col">
              <dt className="text-xs text-muted-foreground">ExploitSpec</dt>
              <dd className="font-mono text-[0.8125rem]">{latest.env.exploitspec}</dd>
            </div>
            <div className="flex flex-col">
              <dt className="text-xs text-muted-foreground">VAmPI commit</dt>
              <dd className="font-mono text-[0.8125rem]">{latest.env.vampi_commit.slice(0, 12)}</dd>
            </div>
          </>
        )}
        <div className="flex flex-col">
          <dt className="text-xs text-muted-foreground">Labels sha</dt>
          <dd className="font-mono text-[0.8125rem] break-all">{latest.dataset.labels_sha}</dd>
        </div>
      </dl>
    </div>
  );
}
