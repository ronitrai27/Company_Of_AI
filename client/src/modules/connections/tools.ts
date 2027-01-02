// The tools of each connected app that an agent can get. We chose the ones people really use.
// Each group follows one switch in Settings, which says if agents ask first. Here is only who has which tool.
// Contract: shared/tools.json. A tool added there is added here too

import { APPS } from "./apps.ts";

/** read: always allowed. The others are the names of their settings. */
export type ToolKind =
  | "read"
  | "drafts"
  | "edits"
  | "send"
  | "post"
  | "spend"
  | "delete";
export type ToolGroup = {
  title: string;
  kind: ToolKind;
  /** set when only this role has them, although others use the app too */
  only?: "GTM";
  /** its name, and what the user reads */
  tools: Record<string, string>;
};

export const APP_TOOLS: Record<string, ToolGroup[]> = {
  gmail: [
    {
      title: "Read",
      kind: "read",
      tools: {
        gmail_search: "Find emails",
        gmail_read: "Open an email",
        gmail_read_thread: "Open a conversation",
        gmail_get_attachment: "Open an attachment",
        gmail_list_drafts: "List drafts",
        gmail_read_draft: "Open a draft",
        gmail_list_labels: "List labels",
        gmail_find_contact: "Find a contact",
      },
    },
    {
      title: "Draft",
      kind: "drafts",
      tools: {
        gmail_draft: "Write a draft",
        gmail_edit_draft: "Change a draft",
      },
    },
    {
      title: "Send",
      kind: "send",
      tools: {
        gmail_send: "Send an email",
        gmail_reply: "Reply to a conversation",
        gmail_forward: "Forward an email",
        gmail_send_draft: "Send a draft",
      },
    },
    {
      title: "Organise",
      kind: "edits",
      tools: {
        gmail_label: "Label, archive or mark an email as read",
        gmail_label_thread: "Label or archive a conversation",
        gmail_label_many: "Label or archive many emails at once",
        gmail_create_label: "Create a label",
      },
    },
    {
      title: "Delete",
      kind: "delete",
      tools: {
        gmail_trash: "Move an email to trash",
        gmail_trash_thread: "Move a conversation to trash",
        gmail_delete_draft: "Delete a draft",
      },
    },
  ],
  notion: [
    {
      title: "Read",
      kind: "read",
      tools: {
        notion_search: "Find pages and databases",
        notion_read: "Open a page",
        notion_list_blocks: "List the blocks of a page",
        notion_read_database: "Open a database",
        notion_find_rows: "Find rows in a database",
        notion_read_row: "Open a row",
        notion_read_comments: "Read comments",
        notion_list_people: "List people",
      },
    },
    {
      title: "Pages",
      kind: "edits",
      tools: {
        notion_create_page: "Create a page",
        notion_add_to_page: "Add to a page",
        notion_edit_block: "Edit a block",
        notion_rewrite_page: "Rewrite a page",
        notion_move_page: "Move a page",
        notion_copy_page: "Copy a page",
      },
    },
    {
      title: "Databases",
      kind: "edits",
      tools: {
        notion_create_database: "Create a database",
        notion_add_row: "Add a row",
        notion_update_row: "Update a row",
        notion_upsert_rows: "Add or update many rows",
      },
    },
    {
      title: "Comments",
      kind: "send",
      tools: {
        notion_comment: "Write a comment",
      },
    },
    {
      title: "Delete",
      kind: "delete",
      tools: {
        notion_delete_page: "Move a page to trash",
        notion_delete_block: "Delete a block",
      },
    },
  ],
  googledocs: [
    {
      title: "Read",
      kind: "read",
      tools: {
        googledocs_search: "Find documents",
        googledocs_read: "Open a document",
        googledocs_outline: "See the parts of a document",
        googledocs_about: "See who changed a document, and when",
        googledocs_sharing: "See who can open a document",
        googledocs_pdf: "Make a PDF",
      },
    },
    {
      title: "Documents",
      kind: "edits",
      tools: {
        googledocs_create: "Create a document",
        googledocs_copy: "Copy a document",
        googledocs_add: "Add to a document",
        googledocs_replace_text: "Replace words",
        googledocs_rewrite: "Rewrite a document",
        googledocs_add_tab: "Add a tab",
        googledocs_rename_tab: "Rename a tab",
      },
    },
    {
      title: "Tables",
      kind: "edits",
      tools: {
        googledocs_add_table: "Add a table",
        googledocs_add_table_row: "Add a row to a table",
        googledocs_fill_cell: "Fill a cell",
      },
    },
    {
      title: "Delete",
      kind: "delete",
      tools: {
        googledocs_delete_text: "Delete text",
        googledocs_delete_table_row: "Delete a table row",
        googledocs_delete_tab: "Delete a tab",
      },
    },
  ],
  // only the Researcher, and only reading: these apps can do more, but it does not get that
  google_search_console: [
    {
      title: "Read",
      kind: "read",
      tools: {
        search_console_sites: "See your websites",
        search_console_searches: "See what people search to find you",
        search_console_page: "Check how Google sees a page",
        search_console_sitemaps: "See your sitemaps",
      },
    },
  ],
  google_analytics: [
    {
      title: "Read",
      kind: "read",
      tools: {
        analytics_sites: "See your websites and apps",
        analytics_report: "See visitors, pages and where they come from",
        analytics_live: "See who is on your site now",
        analytics_funnel: "See where visitors drop off",
        analytics_fields: "See which numbers it can show",
      },
    },
  ],
  reddit: [
    {
      title: "Read",
      kind: "read",
      tools: {
        reddit_search: "Search posts",
        reddit_communities: "Find communities",
        reddit_posts: "Read the posts of a community",
        reddit_comments: "Read the comments on a post",
      },
    },
    {
      title: "More to read",
      kind: "read",
      only: "GTM",
      tools: {
        reddit_community: "See what a community is and how big",
        reddit_rules: "Read the rules of a community",
        reddit_community_comments: "Read the newest comments of a community",
        reddit_user: "See who a user is",
        reddit_user_activity: "See what a user posted and commented",
        reddit_inbox: "Read your messages and replies",
        reddit_mentions: "See who mentioned you",
      },
    },
    {
      title: "Posts and comments",
      kind: "post",
      only: "GTM",
      tools: {
        reddit_write_post: "Write a post",
        reddit_write_comment: "Reply to a post or comment",
        reddit_edit: "Change your post or comment",
      },
    },
    {
      title: "Private messages",
      kind: "send",
      only: "GTM",
      tools: {
        reddit_message: "Send a private message",
      },
    },
    {
      title: "Delete",
      kind: "delete",
      only: "GTM",
      tools: {
        reddit_delete_post: "Delete your post",
        reddit_delete_comment: "Delete your comment",
      },
    },
  ],
  youtube: [
    {
      title: "Read",
      kind: "read",
      tools: {
        youtube_search: "Search videos and channels",
        youtube_videos: "See the details and views of videos",
        youtube_comments: "Read the comments on a video",
        youtube_channel: "See the numbers of a channel",
        youtube_channel_videos: "List the videos of a channel",
      },
    },
  ],
  // only GTM
  googlecalendar: [
    {
      title: "Read",
      kind: "read",
      tools: {
        googlecalendar_find_meetings: "Find meetings",
        googlecalendar_all_meetings: "See the meetings of all calendars",
        googlecalendar_read_meeting: "Open a meeting",
        googlecalendar_repeats: "See the dates of a repeating meeting",
        googlecalendar_free_times: "Find free times",
        googlecalendar_busy_times: "See when people are busy",
        googlecalendar_calendars: "List calendars",
        googlecalendar_calendar: "Open the details of a calendar",
        googlecalendar_settings: "See the calendar settings",
        googlecalendar_now: "Check the date and time",
        googlecalendar_me: "See whose calendar is connected",
        googlecalendar_access: "See who can open a calendar",
      },
    },
    {
      title: "Meetings",
      kind: "edits",
      tools: {
        googlecalendar_create_meeting: "Create a meeting",
        googlecalendar_create_calendar: "Create a calendar",
      },
    },
    {
      title: "Guests",
      kind: "send",
      tools: {
        googlecalendar_change_meeting: "Change a meeting",
        googlecalendar_remove_guest: "Remove a guest from a meeting",
        googlecalendar_move_meeting: "Move a meeting to another calendar",
      },
    },
    {
      title: "Delete",
      kind: "delete",
      tools: {
        googlecalendar_delete_meeting: "Delete a meeting",
      },
    },
  ],
  calendly: [
    {
      title: "Read",
      kind: "read",
      tools: {
        calendly_me: "See whose Calendly is connected",
        calendly_user: "Open a user",
        calendly_meetings: "List booked meetings",
        calendly_meeting: "Open a booked meeting",
        calendly_invitees: "See who booked a meeting",
        calendly_invitee: "Open one person's booking",
        calendly_meeting_types: "List meeting types",
        calendly_meeting_type: "Open a meeting type",
        calendly_open_times: "See open times to book",
        calendly_busy_times: "See busy times",
        calendly_working_hours: "See working hours",
        calendly_type_hours: "See the hours of a meeting type",
        calendly_forms: "List booking forms",
        calendly_form_answers: "Read what people filled into a form",
        calendly_no_show: "Open a no-show",
        calendly_places: "See meeting places",
      },
    },
    {
      title: "Links and meeting types",
      kind: "edits",
      tools: {
        calendly_booking_link: "Make a one-time booking link",
        calendly_custom_link: "Make a booking link with its own settings",
        calendly_one_off: "Make a one-off meeting",
        calendly_create_type: "Create a meeting type",
        calendly_change_type: "Change a meeting type",
      },
    },
    {
      title: "No-shows",
      kind: "edits",
      tools: {
        calendly_mark_no_show: "Mark someone as a no-show",
        calendly_undo_no_show: "Take back a no-show",
      },
    },
    {
      title: "Bookings",
      kind: "send",
      tools: {
        calendly_book: "Book a meeting for someone",
        calendly_cancel: "Cancel a booked meeting",
      },
    },
  ],
  hubspot: [
    {
      title: "Read",
      kind: "read",
      tools: {
        hubspot_search_contacts: "Find contacts",
        hubspot_read_contact: "Open a contact",
        hubspot_search_companies: "Find companies",
        hubspot_read_company: "Open a company",
        hubspot_search_deals: "Find deals",
        hubspot_read_deal: "Open a deal",
        hubspot_search_emails: "Find logged emails",
        hubspot_contact_notes: "See the notes on a contact",
        hubspot_contact_tasks: "See the tasks on a contact",
        hubspot_company_activity: "See what happened with a company",
        hubspot_deal_activity: "See what happened on a deal",
        hubspot_linked_records: "See what a record is linked to",
        hubspot_pipelines: "List pipelines",
        hubspot_stages: "List the stages of a pipeline",
        hubspot_owners: "List owners",
        hubspot_contact_fields: "List the fields of a contact",
        hubspot_record_fields: "List the fields of companies and deals",
        hubspot_search_lists: "Find lists",
        hubspot_read_list: "Open a list",
        hubspot_lists_of_record: "See which lists someone is on",
        hubspot_forms: "List forms",
        hubspot_form_answers: "Read what people filled into a form",
        hubspot_meeting_links: "List meeting links",
        hubspot_sequences: "List email sequences",
        hubspot_sequence_of_contact: "See the sequence a contact is in",
      },
    },
    {
      title: "Contacts and companies",
      kind: "edits",
      tools: {
        hubspot_create_contact: "Add a contact",
        hubspot_update_contact: "Change a contact",
        hubspot_save_contacts: "Add or change many contacts",
        hubspot_create_company: "Add a company",
        hubspot_update_company: "Change a company",
        hubspot_link_records: "Link two records",
      },
    },
    {
      title: "Deals and activity",
      kind: "edits",
      tools: {
        hubspot_create_deal: "Create a deal",
        hubspot_update_deal: "Change a deal",
        hubspot_add_note: "Add a note",
        hubspot_add_task: "Add a task",
        hubspot_log_meeting: "Log a meeting",
        hubspot_log_email: "Log an email",
      },
    },
    {
      title: "Lists",
      kind: "edits",
      tools: {
        hubspot_create_list: "Create a list",
        hubspot_change_list: "Add or remove people on a list",
      },
    },
    {
      title: "Sequences",
      kind: "send",
      tools: {
        hubspot_start_sequence: "Start emailing a contact with a sequence",
      },
    },
    {
      title: "Delete",
      kind: "delete",
      tools: {
        hubspot_delete_contact: "Delete a contact",
        hubspot_delete_company: "Delete a company",
        hubspot_delete_deal: "Delete a deal",
        hubspot_delete_note: "Delete a note",
        hubspot_delete_task: "Delete a task",
      },
    },
  ],
  apollo: [
    {
      title: "Read",
      kind: "read",
      tools: {
        apollo_search_people: "Find new people to sell to",
        apollo_read_company: "Open a company",
        apollo_job_posts: "See the jobs a company is hiring for",
        apollo_company_news: "Find news about companies",
        apollo_search_contacts: "Find your saved contacts",
        apollo_read_contact: "Open a contact",
        apollo_search_accounts: "Find your saved companies",
        apollo_search_sequences: "List email sequences",
        apollo_contact_history: "See what a contact got from sequences",
        apollo_sent_emails: "Find sent outreach emails",
        apollo_read_emails: "Read sent outreach emails",
        apollo_email_activity: "See opens and clicks of an email",
        apollo_mailboxes: "List sending mailboxes",
        apollo_lists: "List your lists",
        apollo_contact_stages: "List contact stages",
        apollo_deals: "List deals",
        apollo_deal_stages: "List deal stages",
        apollo_credits: "Check how many credits are left",
      },
    },
    {
      title: "Uses Apollo credits",
      kind: "spend",
      tools: {
        apollo_find_email: "Get a person's email and details",
        apollo_find_emails: "Get emails for up to 10 people",
        apollo_search_companies: "Find new companies",
        apollo_company_details: "Get the details of a company",
      },
    },
    {
      title: "Contacts and deals",
      kind: "edits",
      tools: {
        apollo_create_contact: "Add a contact",
        apollo_update_contact: "Change a contact",
        apollo_set_stage: "Change the stage of contacts",
        apollo_save_people: "Save people from a search as contacts",
        apollo_create_list: "Create a list",
        apollo_add_to_list: "Add people or companies to a list",
        apollo_remove_from_list: "Take people or companies off a list",
        apollo_create_deal: "Create a deal",
        apollo_update_deal: "Change a deal",
      },
    },
    {
      title: "Drafts",
      kind: "drafts",
      tools: {
        apollo_draft_email: "Write an email draft",
      },
    },
    {
      title: "Sequences",
      kind: "edits",
      tools: {
        apollo_create_sequence: "Create an email sequence",
        apollo_stop_sequence: "Stop a sequence",
        apollo_stop_contact: "Pause or finish a contact in a sequence",
      },
    },
    {
      title: "Outreach",
      kind: "send",
      tools: {
        apollo_add_step: "Add a step to a sequence",
        apollo_add_to_sequence: "Put contacts in a sequence",
        apollo_start_sequence: "Start a sequence",
        apollo_send_email: "Send a drafted email",
      },
    },
  ],
  hunter: [
    {
      title: "Read",
      kind: "read",
      tools: {
        hunter_credits: "Check how many credits are left",
        hunter_email_count: "Count the emails known for a company",
        hunter_discover_companies: "Find new companies",
        hunter_leads: "Find your saved leads",
        hunter_lead: "Open a saved lead",
        hunter_lead_lists: "List your lead lists",
        hunter_companies: "List your saved companies",
        hunter_sequences: "List email sequences",
        hunter_sequence: "Open an email sequence",
        hunter_messages: "See sent emails and replies",
      },
    },
    {
      title: "Uses Hunter credits",
      kind: "spend",
      tools: {
        hunter_domain_search: "Find the emails at a company",
        hunter_find_email: "Find one person's email",
        hunter_verify_email: "Check that an email address works",
        hunter_person_and_company: "Get a person and their company",
        hunter_company: "Get the details of a company",
      },
    },
    {
      title: "Leads",
      kind: "edits",
      tools: {
        hunter_save_lead: "Add or change a saved lead",
        hunter_update_lead: "Change a saved lead",
        hunter_create_list: "Create a lead list",
      },
    },
    {
      title: "Delete",
      kind: "delete",
      tools: {
        hunter_delete_lead: "Delete a saved lead",
      },
    },
  ],
  fathom: [
    {
      title: "Read",
      kind: "read",
      tools: {
        fathom_meetings: "List recorded meetings",
        fathom_summary: "Read the summary of a meeting",
        fathom_transcript: "Read the transcript of a meeting",
        fathom_team_members: "List team members",
        fathom_teams: "List teams",
      },
    },
  ],
  googlesheets: [
    {
      title: "Read",
      kind: "read",
      tools: {
        googlesheets_search: "Find spreadsheets",
        googlesheets_about: "Open a spreadsheet's details",
        googlesheets_tabs: "List the tabs",
        googlesheets_read: "Read cells",
        googlesheets_read_many: "Read several ranges",
        googlesheets_find_row: "Find a row",
        googlesheets_totals: "Add up or count a column",
      },
    },
    {
      title: "Rows and cells",
      kind: "edits",
      tools: {
        googlesheets_create: "Create a spreadsheet",
        googlesheets_add_tab: "Add a tab",
        googlesheets_add_rows: "Add rows",
        googlesheets_upsert_rows: "Add or update rows",
        googlesheets_update_cells: "Change cells",
        googlesheets_update_many: "Change several ranges",
        googlesheets_replace: "Find and replace",
      },
    },
    {
      title: "Look",
      kind: "edits",
      tools: {
        googlesheets_format: "Format cells",
        googlesheets_sort: "Sort rows",
        googlesheets_fit_columns: "Fit the columns",
        googlesheets_dropdown: "Add a dropdown",
        googlesheets_rename_tab: "Rename a tab",
        googlesheets_chart: "Make a chart",
      },
    },
    {
      title: "Delete",
      kind: "delete",
      tools: {
        googlesheets_clear: "Empty cells",
        googlesheets_delete_rows: "Delete rows or columns",
        googlesheets_delete_tab: "Delete a tab",
      },
    },
  ],
};

/** Agent and app -> the tools that are on. An app that is missing was never changed. */
export type SavedTools = Record<string, string[]>;

/** The groups of an app that a role has. Without a role: all of them. */
export const groupsOf = (app: string, role?: string) =>
  (APP_TOOLS[app] ?? []).filter(
    (group) => !role || !group.only || group.only === role,
  );

export const toolsOf = (app: string, role?: string) =>
  groupsOf(app, role).flatMap((group) => Object.keys(group.tools));

const ownersOf = (slug: string): readonly string[] | undefined =>
  APPS.find((app) => app.slug === slug)?.only;

/** The apps an agent can use. Some are for specialists only, and the Researcher uses no others. In shared/tools.json:
 *  `roles`. */
export const canUse = (role: string, slug: string) => {
  const only = ownersOf(slug);
  const without: readonly string[] =
    APPS.find((app) => app.slug === slug)?.without ?? [];
  return (
    Boolean(APP_TOOLS[slug]) &&
    !without.includes(role) &&
    (only ? only.includes(role) : role !== "Researcher")
  );
};

/** On from the start, and used without asking: the GTM agent saves the leads it found. `free_for` in shared/tools.json */
const FREE: Record<string, string[]> = {
  GTM: [
    "notion_search",
    "notion_read_database",
    "notion_find_rows",
    "notion_create_page",
    "notion_create_database",
    "notion_add_row",
    "notion_upsert_rows",
    "hubspot_create_contact",
    "hubspot_save_contacts",
    "hubspot_create_company",
    "googlesheets_create",
    "googlesheets_add_tab",
    "googlesheets_add_rows",
    "googlesheets_upsert_rows",
    "googlecalendar_find_meetings",
    "googlecalendar_all_meetings",
    "googlecalendar_read_meeting",
    "googlecalendar_repeats",
    "googlecalendar_free_times",
    "googlecalendar_busy_times",
    "googlecalendar_calendars",
    "googlecalendar_calendar",
    "googlecalendar_settings",
    "googlecalendar_now",
    "googlecalendar_me",
    "googlecalendar_access",
    "calendly_me",
    "calendly_user",
    "calendly_meetings",
    "calendly_meeting",
    "calendly_invitees",
    "calendly_invitee",
    "calendly_meeting_types",
    "calendly_meeting_type",
    "calendly_open_times",
    "calendly_busy_times",
    "calendly_working_hours",
    "calendly_type_hours",
    "calendly_forms",
    "calendly_form_answers",
    "calendly_no_show",
    "calendly_places",
    "fathom_meetings",
    "fathom_summary",
    "fathom_transcript",
    "fathom_team_members",
    "fathom_teams",
    "googlesheets_search",
    "googlesheets_about",
    "googlesheets_tabs",
    "googlesheets_read",
    "googlesheets_read_many",
    "googlesheets_find_row",
    "googlesheets_totals",
  ],
};

export const isFree = (role: string, tool: string) =>
  Boolean(FREE[role]?.includes(tool));

/** What an agent has until the user changes it: an app of its own the reading, the Manager everything but deleting,
 *  the others nothing. And what is free for the role.
 *  server/policy (rules.rs) and agent/agents/shared/tools follow the same rule. */
export const startTools = (role: string, app: string) => {
  if (!canUse(role, app)) return [];
  const owners = ownersOf(app);
  const own = Boolean(owners && !owners.includes("Manager"));
  return groupsOf(app, role).flatMap((group) =>
    Object.keys(group.tools).filter(
      (tool) =>
        isFree(role, tool) ||
        (own
          ? group.kind === "read"
          : role === "Manager" && group.kind !== "delete"),
    ),
  );
};

/** What the user reads for a tool of an app: "Find emails". */
export const toolName = (tool: string) => {
  for (const group of Object.values(APP_TOOLS).flat())
    if (group.tools[tool]) return group.tools[tool];
};
