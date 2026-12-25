import { useEffect, useState } from "react";
import { Summary, label, loadSummary } from "./data";
import Grid from "./Grid";
import Replay from "./Replay";

// what each database is, in the words a visitor needs
const ABOUT: Record<string, string> = {
  chinook_seeded: "Chinook, a music shop. Real names, famous sample data.",
  sakila_seeded: "Sakila, a film rental chain. Real names, famous sample data.",
  chinook_obf: "Chinook with every table and column renamed to t_01, c_001.",
  sakila_obf: "Sakila with every table and column renamed to t_01, c_001.",
  heldout: "A parts distributor invented for this test. No model has seen it.",
};
const ORDER = Object.keys(ABOUT);

export default function App() {
  const [rows, setRows] = useState<Summary[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [dataset, setDataset] = useState("heldout");
  const [picked, setPicked] = useState<string | null>(null);

  useEffect(() => {
    loadSummary().then(setRows, () => setFailed(true));
  }, []);

  if (failed) return <p className="page">The results didn't load. Reload the page to try again.</p>;
  if (!rows) return <p className="page">Loading results</p>;

  const datasets = ORDER.filter((name) => rows.some((r) => r.dataset === name));
  const systems = rows.filter((r) => r.dataset === dataset);
  const shown = systems.find((s) => label(s) === picked) ?? systems[systems.length - 1];

  return (
    <div className="page">
      <header>
        <h1>Hand it a database nobody documented. See what it digs up.</h1>
        <p className="lede">
          Each database below has problems planted in it and its foreign keys removed. Every system
          gets the same job: find how the tables relate and which rows are broken. A claim only
          counts if a query proves it.
        </p>
      </header>

      <nav aria-label="Database">
        {datasets.map((name) => (
          <button key={name} className={name === dataset ? "tab on" : "tab"}
                  onClick={() => { setDataset(name); setPicked(null); }}>
            {name}
          </button>
        ))}
      </nav>
      <p className="about">{ABOUT[dataset]}</p>

      <Grid systems={systems} picked={shown ? label(shown) : null} onPick={setPicked} />
      {shown && <Replay key={`${dataset}/${label(shown)}`} system={shown} />}

      <footer>
        Built from the result files committed in the{" "}
        <a href="https://github.com/21Kart28/schema-archaeology-agent">repository</a>. Nothing on
        this page is computed live.
      </footer>
    </div>
  );
}
