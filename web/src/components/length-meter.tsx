import { percent } from "@/lib/format";
import { FIT_TEXT, lengthFit } from "@/lib/length";
import styles from "./editor.module.css";

/** How much of the available time the translation needs. The mark on the track is 100%. */
export function LengthMeter({ ratio, estimated = false }: { ratio: number; estimated?: boolean }) {
  const fit = lengthFit(ratio);
  const { label, advice } = FIT_TEXT[fit];
  return (
    <div className={styles.length} data-fit={fit}>
      <div className={styles.track} aria-hidden="true">
        <span style={{ width: `${Math.min(ratio / 1.5, 1) * 100}%` }} />
      </div>
      <p className="small">
        <strong>{label}</strong>: needs {estimated ? "about " : ""}
        {percent(ratio)} of the available time. {advice}
      </p>
    </div>
  );
}
