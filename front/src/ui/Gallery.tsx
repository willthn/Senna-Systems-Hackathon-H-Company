import { useState, type ReactNode } from "react";
import { CardsGallery } from "./GalleryCards";
import {
  ActionCard,
  AppHeader,
  Badge,
  Banner,
  Bubble,
  Button,
  CallCard,
  Card,
  CheckItem,
  Composer,
  Field,
  Feed,
  FeedDivider,
  Icon,
  IconButton,
  KeyValue,
  LineBadge,
  Message,
  ProgressPill,
  Row,
  Section,
  Spinner,
  StatusDot,
  StatusPill,
  StepList,
  TaskRow,
  Timeline,
  type IconName,
  type TaskStatus,
} from "./index";

const ICONS: IconName[] = [
  "phone", "phoneHangup", "mic", "micOff", "check", "x", "chevronDown", "chevronRight",
  "externalLink", "stop", "play", "pause", "skipForward", "send", "plus", "alertTriangle",
  "radio", "bus", "clock",
];

const STATUSES: TaskStatus[] = ["idle", "pending", "running", "awaiting", "done", "failed", "stopped"];

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="gallery-section">
      <h2>{title}</h2>
      {children}
    </div>
  );
}

function Sub({ title }: { title: string }) {
  return <div className="gallery-sub">{title}</div>;
}

export function Gallery() {
  const [checked, setChecked] = useState(true);

  return (
    <div className="gallery">
      <h1 className="gallery-title">Senna UI kit</h1>

      <Group title="AppHeader / StatusPill">
        <AppHeader
          subtitle="Emirates - Tram"
          left={<Badge tone="accent">Simulated</Badge>}
          right={
            <>
              <span className="clock">18:44:21</span>
              <StatusPill name="Back" value="Connected" tone="ok" />
              <StatusPill name="SAEIV" value="Simulated" tone="info" />
              <StatusPill name="SIV" value="Unknown" tone="idle" />
              <StatusPill name="Main courante" value="Down" tone="danger" pulse />
            </>
          }
        />
      </Group>

      <Group title="Badge">
        <div className="gallery-row">
          {(["neutral", "accent", "ok", "warn", "danger", "info"] as const).map((t) => (
            <Badge key={t} tone={t}>{t}</Badge>
          ))}
        </div>
      </Group>

      <Group title="StatusDot">
        <div className="gallery-row">
          {(["ok", "warn", "danger", "idle", "info"] as const).map((t) => (
            <StatusDot key={t} tone={t} label={t} />
          ))}
          <StatusDot tone="ok" pulse label="pulse" />
        </div>
      </Group>

      <Group title="Button">
        <Sub title="variants" />
        <div className="gallery-row">
          <Button variant="primary">Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="danger">Danger</Button>
          <Button variant="primary" disabled>Disabled</Button>
        </div>
        <Sub title="sizes + icon" />
        <div className="gallery-row">
          <Button size="sm" variant="primary">Small</Button>
          <Button size="md" variant="primary">Medium</Button>
          <Button variant="secondary" icon={<Icon name="externalLink" size={14} />}>With icon</Button>
        </div>
      </Group>

      <Group title="IconButton">
        <div className="gallery-row">
          <IconButton tone="call" size="lg" icon={<Icon name="phone" size={22} />} label="Answer" />
          <IconButton tone="call" size="lg" icon={<Icon name="phone" size={22} />} label="Ringing" pulse />
          <IconButton tone="danger" size="lg" icon={<Icon name="phoneHangup" size={20} />} label="Hang up" />
          <IconButton tone="ink" size="md" icon={<Icon name="mic" size={18} />} label="Mute" />
          <IconButton tone="neutral" size="md" icon={<Icon name="externalLink" size={16} />} label="Open" />
          <IconButton tone="neutral" size="sm" icon={<Icon name="x" size={13} />} label="Close" />
        </div>
      </Group>

      <Group title="Spinner">
        <div className="gallery-row">
          <Spinner size={12} />
          <Spinner size={18} />
          <Spinner size={24} />
        </div>
      </Group>

      <Group title="Icons">
        <div className="gallery-row">
          {ICONS.map((n) => (
            <span key={n} className="gallery-col" style={{ alignItems: "center", gap: 4 }}>
              <Icon name={n} size={18} />
              <span className="gallery-note">{n}</span>
            </span>
          ))}
        </div>
      </Group>

      <Group title="Banner">
        <Banner
          tone="danger"
          title="Dangerous order: tram 1015 cleared into an occupied section"
          meta={
            <>
              <span className="banner-chip">Autorisation de franchissement 1015 - Signal fermé République V1 - Reprise normale</span>
              <span className="banner-chip">Section REP-DRA V1</span>
            </>
          }
          action={<Button variant="secondary">Stop tram 1015</Button>}
        >
          Tram 1015 was told to pass the red signal at République while section REP-DRA V1 is
          occupied by tram 1022.
        </Banner>
        <div style={{ height: 12 }} />
        <Banner tone="ok" title="Block cleared" action={<Button variant="secondary">View recap</Button>}>
          The pass order was cancelled and tram 1015 held at the signal.
        </Banner>
      </Group>

      <Group title="Card / Field / LineBadge">
        <div className="gallery-row" style={{ alignItems: "flex-start" }}>
          <Card title="Card title" actions={<Badge tone="neutral">tag</Badge>} className="gallery-card-demo">
            <Field label="Vehicle" value="1022" />
            <div style={{ height: 8 }} />
            <Field label="Position" value={<><LineBadge line="T2" /> Dijon Valmy</>} />
          </Card>
          <Card title="Flush" padding={false} className="gallery-card-demo">
            <div style={{ padding: 16 }} className="gallery-note">padding=false body</div>
          </Card>
          <div className="gallery-dark">
            <Field label="Driver" value="Julien MARCHAND" onDark />
            <Field label="Service" value="T209" onDark />
          </div>
        </div>
        <div className="gallery-row" style={{ marginTop: 12 }}>
          <LineBadge line="T1" />
          <LineBadge line="T2" />
        </div>
      </Group>

      <Group title="CallCard">
        <div className="gallery-row" style={{ alignItems: "flex-start" }}>
          <CallCard
            status="ringing"
            direction="inbound"
            title="Tram 1015"
            compact
            detail="Sophie RENAUD · République"
          />
          <CallCard
            status="active"
            direction="inbound"
            title="Tram 1022"
            elapsed="00:24"
            fields={[
              { label: "Driver", value: "Julien MARCHAND" },
              { label: "Service", value: "T209" },
              { label: "Line", value: <><LineBadge line="T2" /> Dijon Valmy</> },
              { label: "Vehicle", value: "1022" },
            ]}
            position={{ label: "Position", value: "Drapeau · REP-DRA V1" }}
            className="gallery-card-demo"
          />
          <CallCard
            status="ended"
            direction="outbound"
            title="David MERCIER"
            elapsed="01:12"
            fields={[
              { label: "Role", value: "Supervisor" },
              { label: "Talky", value: "68" },
            ]}
            className="gallery-card-demo"
          />
        </div>
      </Group>

      <Group title="Feed / Bubble">
        <Feed title="Incident feed" className="gallery-card-demo" footer={<ProgressPill label="Approvals" value={1} total={5} />}>
          <Bubble speaker="driver" showLabel>Control, this is tram 1022.</Bubble>
          <Bubble speaker="controller" showLabel>1022, Control, go ahead.</Bubble>
          <Bubble speaker="driver">I've lost traction just after République.</Bubble>
          <Bubble speaker="senna" showLabel>Senna note</Bubble>
          <Bubble speaker="controller" live>Copy. Stay on board, keep the doors…</Bubble>
          <FeedDivider />
          <div className="feed-section-title">Orchestration</div>
          <Timeline items={[
            { label: "Tram 1022 incident", state: "past" },
            { label: "Call with driver", state: "done" },
            { label: "Procedure to confirm", state: "current" },
            { label: "Replacement buses", state: "pending" },
          ]} />
        </Feed>
      </Group>

      <Group title="ProgressPill">
        <div className="gallery-row">
          <ProgressPill label="Procedure" value={0} total={1} />
          <ProgressPill label="Approvals" value={1} total={5} />
          <ProgressPill label="Actions" value={4} total={5} />
        </div>
      </Group>

      <Group title="Row / TaskRow (all statuses)">
        <div className="gallery-col" style={{ maxWidth: 560 }}>
          {STATUSES.map((s) => (
            <Row key={s} status={s} title={`Status: ${s}`} meta="meta line" />
          ))}
        </div>
        <Sub title="TaskRow pending" />
        <div style={{ maxWidth: 560 }}>
          <TaskRow
            status="pending"
            title="Passenger message on T2 stops"
            meta="Passengers between République and Valmy need the replacement bus information."
            onApprove={() => {}}
            onInspect={() => {}}
            onReject={() => {}}
          />
        </div>
        <Sub title="TaskRow done" />
        <div style={{ maxWidth: 560 }}>
          <TaskRow status="done" title="Call field supervisor" meta="Verified · call" />
        </div>
      </Group>

      <Group title="ActionCard (statuses)">
        <div className="gallery-col" style={{ maxWidth: 560 }}>
          <ActionCard
            target="SIV"
            title="Passenger message on T2 stops"
            reason="Passengers need the replacement bus information."
            status="pending"
          >
            <KeyValue fields={{ Ligne: "T2", Bornes: "REP, DRA, JUN, NAT" }} />
          </ActionCard>
          <div className="action-buttons" style={{ marginTop: -8 }}>
            <Button variant="primary" size="sm">Approve</Button>
            <Button variant="secondary" size="sm">Inspect &amp; edit</Button>
            <Button variant="ghost" size="sm">Reject</Button>
          </div>
          <ActionCard
            target="SAEIV"
            title="Partial terminus on T2"
            reason="T2 is cut between République and Drapeau."
            status="running"
            meta="Agent · 0:18"
          >
            <StepList items={[
              { label: "Open SAEIV", state: "done" },
              { label: "Click 'Régulation' menu", state: "done" },
              { label: "Select 'A - Aller' in 'Sens'", state: "current" },
            ]} />
          </ActionCard>
          <ActionCard
            target="SAEIV"
            title="Hold tram 1003 at Godrans Les Halles"
            status="awaiting"
          >
            <div className="confirm-box">
              <div className="confirm-label">The agent filled in:</div>
              <KeyValue fields={{ Rame: "1003 - T204", "Durée (mn)": "10" }} />
              <div className="confirm-question">Confirm the final click?</div>
              <div className="action-buttons">
                <Button variant="primary" size="sm">Yes</Button>
                <Button variant="secondary" size="sm">No</Button>
              </div>
            </div>
          </ActionCard>
          <ActionCard
            target="Call"
            title="Call field supervisor David MERCIER"
            status="done"
          />
          <ActionCard
            target="SAEIV"
            title="Cancelled action"
            status="stopped"
          />
        </div>
      </Group>

      <Group title="CheckItem / StepList / KeyValue">
        <div className="gallery-row" style={{ alignItems: "flex-start" }}>
          <div className="gallery-col">
            <CheckItem checked={checked} label="Are the doors closed?" hint="heard in call" onToggle={() => setChecked((c) => !c)} />
            <CheckItem checked={false} label="Has a reset been attempted?" />
          </div>
          <StepList items={[
            { label: "Done step", state: "done" },
            { label: "Current step", state: "current" },
            { label: "Pending step", state: "pending" },
            { label: "Failed step", state: "failed" },
          ]} />
          <KeyValue fields={{ Rame: "1003 - T204", Arrêt: "GOD - Godrans Les Halles", "Durée (mn)": "10" }} />
        </div>
      </Group>

      <Group title="Message / Composer / Section">
        <div style={{ maxWidth: 560 }}>
          <Message role="senna" time="18:42:45">
            Call with tram 1022 ended. Based on the driver&apos;s answers, I recommend this procedure.
          </Message>
          <Message role="controller" time="18:44:02">
            Can 1015 pass the République signal?
          </Message>
          <div style={{ marginTop: 24 }}>
            <Composer placeholder="Ask Senna about the procedure…" />
          </div>
        </div>
        <div style={{ maxWidth: 360, marginTop: 24 }}>
          <Section title="Actions" meta="1 of 5 done">
            <div className="gallery-note">section body content</div>
          </Section>
          <Section title="Legacy systems">
            <div className="legacy-row"><StatusDot tone="ok" /><span className="legacy-name">SAEIV</span><span className="legacy-value">Connected</span></div>
          </Section>
        </div>
      </Group>
      <CardsGallery />
    </div>
  );
}
