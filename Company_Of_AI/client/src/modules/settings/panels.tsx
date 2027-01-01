// What is on each tab of the settings page.
import { toast } from "sonner";
import {
  AlwaysOn,
  Choice,
  Lines,
  NumberInput,
  Row,
  Section,
  Select,
  Switch,
} from "./fields";
import {
  LIMITS,
  type Mode,
  type NumberKey,
  type Problems,
  type Settings,
} from "./options";

import { timeOptions, zoneOptions } from "./times";

type PanelProps = {
  settings: Settings;
  problems: Problems;
  change: (part: Partial<Settings>) => void;
};

export function General({ settings: s, problems, change }: PanelProps) {
  return (
    <>
      <Section
        title="Your team"
        about="Stop everyone at once, or choose how they handle a request that isn't clear."
      >
        <Row
          label="Pause all agents"
          hint="They stop before their next step and keep their progress."
        >
          <Switch on={s.paused} onChange={(paused) => change({ paused })} />
        </Row>
        <Row
          label="When a request is unclear"
          hint="Ask you what matters, or make a fair guess and write it on the card."
        >
          <Choice
            value={s.unclear}
            onChange={(unclear) => change({ unclear })}
            options={[
              ["ask", "Ask me"],
              ["assume", "Make a guess"],
            ]}
          />
        </Row>
      </Section>

      <Section
        title="Time"
        about="Agents can work at any hour. Quiet hours only stop them from messaging you."
      >
        <Row
          label="Time zone"
          hint="Daily limits start again at midnight here."
          error={problems.timeZone}
        >
          <Select
            value={s.timeZone}
            onChange={(timeZone) => change({ timeZone })}
            options={zoneOptions(s.timeZone)}
            className="w-64"
          />
        </Row>
        <Row
          label="Quiet hours"
          hint="Questions and approvals wait until they end."
        >
          <Switch
            on={s.quietHours}
            onChange={(quietHours) => change({ quietHours })}
          />
        </Row>
        {s.quietHours && (
          <Row
            label="From and to"
            hint="These can run past midnight."
            error={problems.quietFrom ?? problems.quietTo}
          >
            <div className="flex items-center gap-2.5 text-sm text-neutral-600">
              <Select
                label="Quiet hours start"
                className="w-28"
                options={timeOptions(s.quietFrom)}
                value={s.quietFrom}
                onChange={(quietFrom) => change({ quietFrom })}
              />
              to
              <Select
                label="Quiet hours end"
                className="w-28"
                options={timeOptions(s.quietTo)}
                value={s.quietTo}
                onChange={(quietTo) => change({ quietTo })}
              />
            </div>
          </Row>
        )}
      </Section>
    </>
  );
}

export function Budgets({ settings: s, problems, change }: PanelProps) {
  const number = (
    key: NumberKey,
    unit: { before?: string; after?: string },
  ) => (
    <NumberInput
      value={s[key]}
      onChange={(value) => change({ [key]: value })}
      limits={LIMITS[key] as [number, number]}
      {...unit}
    />
  );
  return (
    <>
      <Section
        title="Spending"
        about="At a limit, work stops, its progress is kept and you are asked. Only you can raise one."
      >
        <Row
          label="Monthly budget"
          hint="The most all agents together can spend in a month."
          error={problems.monthlyUsd}
        >
          {number("monthlyUsd", { before: "$" })}
        </Row>
        <Row
          label="Daily budget"
          hint="Stops one busy day from using up the month."
          error={problems.dailyUsd}
        >
          {number("dailyUsd", { before: "$" })}
        </Row>
        <Row
          label="Tell me early"
          hint="Get a message when this much of a budget is used."
          error={problems.warnAt}
        >
          {number("warnAt", { after: "%" })}
        </Row>
      </Section>

      <Section
        title="Shared computer"
        about="Agents borrow it for websites that need clicking, such as testing your app."
      >
        <Row
          label="Time per day"
          hint="For the whole team. Set 0 to switch it off."
          error={problems.computerMinutes}
        >
          {number("computerMinutes", { after: "minutes" })}
        </Row>
      </Section>
    </>
  );
}

export function Reliability({ settings: s, change }: PanelProps) {
  return (
    <>
      <Section
        title="When something fails"
        about="Agents try to solve a problem themselves before it reaches you."
      >
        <Row
          label="If an agent is still stuck"
          hint="The Manager can change the plan or ask someone else first."
        >
          <Choice
            value={s.whenStuck}
            onChange={(whenStuck) => change({ whenStuck })}
            options={[
              ["manager", "Manager first"],
              ["me", "Tell me"],
            ]}
          />
        </Row>
      </Section>

      <Section
        title="Built in"
        about="These protect your work, so they can't be switched off."
      >
        <Row
          label="Proof before done"
          hint="A task is done only when we can see that it was delivered."
        >
          <AlwaysOn />
        </Row>
        <Row
          label="No repeated actions"
          hint="After a crash, agents check what already happened before they try again."
        >
          <AlwaysOn />
        </Row>
      </Section>
    </>
  );
}

const MODES = [
  ["allow", "Allow"],
  ["ask", "Ask me"],
  ["never", "Never"],
] as const;

/** What agents do with one kind of action. Allow is red and says so in a toast, because nobody checks it first. */
function Permission({
  label,
  hint,
  value,
  onChange,
}: {
  label: string;
  hint: string;
  value: Mode;
  onChange: (mode: Mode) => void;
}) {
  const pick = (mode: Mode) => {
    onChange(mode);
    if (mode === "allow")
      toast.warning(`You set "${label}" to Allow`, {
        id: "allow", // one toast, also when several are switched
        description: "Agents won't ask you first. Save to start using it.",
      });
    else toast.dismiss("allow");
  };
  return (
    <Row label={label} hint={hint}>
      <Choice value={value} onChange={pick} options={MODES} risky="allow" />
    </Row>
  );
}

export function Permissions({ settings: s, problems, change }: PanelProps) {
  return (
    <>
      <Section
        title="Everyday work"
        about="The work agents do all day. Reading and searching never need your yes."
      >
        <Permission
          label="Write drafts"
          hint="Emails, documents and posts. Sending them is a setting of its own."
          value={s.drafts}
          onChange={(drafts) => change({ drafts })}
        />
        <Permission
          label="Update your apps"
          hint="Changes you can undo, such as a Notion page."
          value={s.edits}
          onChange={(edits) => change({ edits })}
        />
      </Section>

      <Section
        title="Risky actions"
        about="Other people see these, or they can't be undone. On Allow, agents don't wait for you."
      >
        <Permission
          label="Send messages"
          hint="Emails, chats and calendar invites."
          value={s.send}
          onChange={(send) => change({ send })}
        />
        <Permission
          label="Post in public"
          hint="Social media, blogs and comments."
          value={s.post}
          onChange={(post) => change({ post })}
        />
        <Permission
          label="Create accounts"
          hint="Signing up on a website for you."
          value={s.signup}
          onChange={(signup) => change({ signup })}
        />
        <Permission
          label="Spend money"
          hint="Purchases, ads and subscriptions."
          value={s.spend}
          onChange={(spend) => change({ spend })}
        />
        <Permission
          label="Delete things"
          hint="Files, records and messages."
          value={s.delete}
          onChange={(value) => change({ delete: value })}
        />
        <Row
          label="Requests wait for"
          hint="After this, an unanswered request is cancelled."
        >
          <Choice
            value={s.approvalHours}
            onChange={(approvalHours) => change({ approvalHours })}
            options={[
              [6, "6 hours"],
              [12, "12 hours"],
              [24, "1 day"],
            ]}
          />
        </Row>
      </Section>

      <Section
        title="Safety"
        about="Keep agents away from places they shouldn't go."
      >
        <Row
          stacked
          label="Blocked websites"
          hint="One per line. Subdomains are blocked too."
          error={problems.blockedSites}
        >
          <Lines
            value={s.blockedSites}
            onChange={(blockedSites) => change({ blockedSites })}
            placeholder={"example.com\nbank.example.org"}
          />
        </Row>
        <Row
          label="Passwords stay hidden"
          hint="Agents use your connected apps without seeing the passwords or keys."
        >
          <AlwaysOn />
        </Row>
      </Section>
    </>
  );
}
