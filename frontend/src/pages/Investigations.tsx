import { Layout } from "../components/Layout";
import { TraceTable } from "../components/TraceTable";
import { useTraces } from "../hooks/useDetections";

/** Every trace under detection, across applications. */
export function Investigations() {
  const { traces, loading } = useTraces();

  return (
    <Layout pageTitle="Investigations">
      <div className="flex flex-col gap-8 py-2">
        <div className="max-w-3xl">
          <h1 className="ioc-title text-3xl md:text-4xl">Investigations</h1>
          <p className="ioc-copy mt-3 max-w-2xl text-[15px]">
            One per trace. The detector answers after the rounds it is given;
            each row shows the newest answer.
          </p>
        </div>
        <div className="ioc-glass rounded-xl">
          {loading ? (
            <p className="ioc-faint px-6 py-8 text-center text-sm font-light">
              Loading investigations...
            </p>
          ) : traces.length === 0 ? (
            <p className="ioc-copy px-6 py-10 text-center">
              No investigations yet.
            </p>
          ) : (
            <TraceTable traces={traces} showApplication />
          )}
        </div>
      </div>
    </Layout>
  );
}
