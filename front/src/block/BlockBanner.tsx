import { useState } from "react";
import { sendCommand, useCockpit } from "../bus";
import { Banner, Button, Spinner } from "../ui";
import "./block.css";

const SOURCE_LABEL = { radio: "Radio order", saeiv: "SAEIV order" } as const;

/** Full-width safety banner under the top bar: red on block.alert, green on block.cleared. */
export function BlockBanner() {
  const block = useCockpit((s) => s.state.block);
  const resolution = useCockpit((s) => s.blockResolution);
  const [stoppingId, setStoppingId] = useState<string | null>(null);
  const [dismissedId, setDismissedId] = useState<string | null>(null);

  if (!block || dismissedId === block.block_id) return null;

  const chips = (
    <>
      <span className="banner-chip" title={SOURCE_LABEL[block.source]}>
        {block.order}
      </span>
      <span className="banner-chip">Section {block.section}</span>
      <span className="banner-chip">{SOURCE_LABEL[block.source]}</span>
    </>
  );

  if (block.status === "cleared") {
    return (
      <div className="block-banner block-banner-cleared">
        <Banner
          tone="ok"
          title={`Tram ${block.vehicle} stopped, block cleared`}
          meta={chips}
          action={
            <Button variant="secondary" size="md" onClick={() => setDismissedId(block.block_id)}>
              Dismiss
            </Button>
          }
        >
          {resolution ?? "The dangerous order was stopped."}
        </Banner>
      </div>
    );
  }

  const stopping = stoppingId === block.block_id;
  return (
    <div className="block-banner">
      <Banner
        tone="danger"
        title={block.title}
        meta={chips}
        action={
          <Button
            variant="secondary"
            size="md"
            disabled={stopping}
            icon={stopping ? <Spinner size={12} /> : undefined}
            onClick={() => {
              setStoppingId(block.block_id);
              void sendCommand("block.stop", { block_id: block.block_id });
            }}
          >
            {stopping ? `Stopping tram ${block.vehicle}…` : `Stop tram ${block.vehicle}`}
          </Button>
        }
      >
        {block.explanation}
      </Banner>
    </div>
  );
}
