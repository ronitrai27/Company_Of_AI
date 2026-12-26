// What is on each tab of the settings page.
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

export function Reliability({ settings: s, problems, change }: PanelProps) {
  return (
    <>
      <Section
        title="When something fails"
        about="Agents try to solve a problem themselves before it reaches you."
      >
        <Row
          label="Retries"
          hint="How often to try a failed step again."
          error={problems.retries}
        >
          <NumberInput
            value={s.retries}
            onChange={(retries) => change({ retries })}
            limits={LIMITS.retries as [number, number]}
            after="times"
          />
        </Row>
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
        title="Quality"
        about="A second AI checks finished work against what you asked for."
      >
        <Row
          label="Rounds of fixes"
          hint="How often work can go back before the Manager steps in."
          error={problems.fixRounds}
        >
          <NumberInput
            value={s.fixRounds}
            onChange={(fixRounds) => change({ fixRounds })}
            limits={LIMITS.fixRounds as [number, number]}
            after="rounds"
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

const FREE = [
  ["allow", "Allow"],
  ["ask", "Ask me"],
  ["never", "Never"],
] as const;
const GUARDED = [
  ["ask", "Ask me"],
  ["never", "Never"],
] as const;

export function Permissions({ settings: s, problems, change }: PanelProps) {
  return (
    <>
      <Section
        title="Everyday work"
        about="Easy to undo, so agents can do it without waiting for you. Reading and searching are always allowed."
      >
        <Row label="Write drafts" hint="Emails, documents and posts, not sent.">
          <Choice
            value={s.drafts}
            onChange={(drafts) => change({ drafts })}
            options={FREE}
          />
        </Row>
        <Row
          label="Update your apps"
          hint="Changes you can undo, such as a Notion page."
        >
          <Choice
            value={s.edits}
            onChange={(edits) => change({ edits })}
            options={FREE}
          />
        </Row>
      </Section>

      <Section
        title="Needs your yes"
        about="Other people see these, or they can't be undone. Agents always ask first."
      >
        <Row label="Send messages" hint="Emails, chats and calendar invites.">
          <Choice
            value={s.send}
            onChange={(send) => change({ send })}
            options={GUARDED}
          />
        </Row>
        <Row label="Post in public" hint="Social media, blogs and comments.">
          <Choice
            value={s.post}
            onChange={(post) => change({ post })}
            options={GUARDED}
          />
        </Row>
        <Row label="Create accounts" hint="Signing up on a website for you.">
          <Choice
            value={s.signup}
            onChange={(signup) => change({ signup })}
            options={GUARDED}
          />
        </Row>
        <Row label="Spend money" hint="Purchases, ads and subscriptions.">
          <Choice
            value={s.spend}
            onChange={(spend) => change({ spend })}
            options={GUARDED}
          />
        </Row>
        <Row label="Delete things" hint="Files, records and messages.">
          <Choice
            value={s.delete}
            onChange={(value) => change({ delete: value })}
            options={GUARDED}
          />
        </Row>
        <Row
          label="Requests wait for"
          hint="After this, an unanswered request is cancelled."
        >
          <Choice
            value={s.approvalDays}
            onChange={(approvalDays) => change({ approvalDays })}
            options={[
              [1, "1 day"],
              [3, "3 days"],
              [7, "7 days"],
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
