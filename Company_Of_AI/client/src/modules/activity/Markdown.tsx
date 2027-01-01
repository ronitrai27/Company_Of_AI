// What an agent says, with its bold words, lists, tables and code. The text comes from a model that has read emails and
// web pages, so it is never trusted: HTML stays plain text, only web and email links work, and pictures are not
// loaded (the address of a picture could carry something secret out).
import { memo } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import breaks from "remark-breaks";
import gfm from "remark-gfm";
import { tidy } from "./tidy";

const PLUGINS = [gfm, breaks];

const heading = "mt-3 mb-1 text-sm font-semibold first:mt-0";
const PARTS: Components = {
  h1: ({ children }) => <h3 className={heading}>{children}</h3>,
  h2: ({ children }) => <h3 className={heading}>{children}</h3>,
  h3: ({ children }) => <h4 className={heading}>{children}</h4>,
  h4: ({ children }) => <h5 className={heading}>{children}</h5>,
  p: ({ children }) => <p className="my-2 first:mt-0 last:mb-0">{children}</p>,
  strong: ({ children }) => (
    <strong className="font-semibold">{children}</strong>
  ),
  ul: ({ children }) => (
    <ul className="my-2 list-disc space-y-1 pl-5 marker:text-neutral-600">
      {children}
    </ul>
  ),
  ol: ({ children, start }) => (
    <ol
      start={start}
      className="my-2 list-decimal space-y-1 pl-5 marker:text-neutral-600"
    >
      {children}
    </ol>
  ),
  a: ({ children, href }) =>
    href ? (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer nofollow"
        className="rounded-sm underline decoration-neutral-400 underline-offset-2 outline-none hover:decoration-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900"
      >
        {children}
      </a>
    ) : (
      <span>{children}</span>
    ),
  img: ({ alt }) => <span>{alt}</span>,
  blockquote: ({ children }) => (
    <blockquote className="my-2 border-l-2 border-neutral-300 pl-3 text-neutral-600">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="my-3 border-neutral-300" />,
  code: ({ children }) => (
    <code className="rounded bg-neutral-100 px-1 py-0.5 font-mono text-xs">
      {children}
    </code>
  ),
  pre: ({ children }) => (
    <pre className="my-2 overflow-x-auto rounded-md border border-neutral-300 bg-neutral-50 p-3 [&>code]:bg-transparent [&>code]:p-0">
      {children}
    </pre>
  ),
  table: ({ children }) => (
    <div className="my-2 overflow-x-auto rounded-md border border-neutral-300">
      <table className="w-full border-collapse text-left [&_tr:last-child>td]:border-b-0">
        {children}
      </table>
    </div>
  ),
  th: ({ children, style }) => (
    <th
      style={style}
      className="border-b border-neutral-300 bg-neutral-50 px-2.5 py-1.5 font-medium whitespace-nowrap"
    >
      {children}
    </th>
  ),
  td: ({ children, style }) => (
    <td
      style={style}
      className="border-b border-neutral-300 px-2.5 py-1.5 align-top"
    >
      {children}
    </td>
  ),
};

/** writing: the text is not finished yet. */
export const Markdown = memo(function Markdown({
  text,
  writing = false,
}: {
  text: string;
  writing?: boolean;
}) {
  return (
    <div className="mt-2 text-[13px] leading-relaxed wrap-anywhere text-neutral-900 tabular-nums">
      <ReactMarkdown remarkPlugins={PLUGINS} components={PARTS}>
        {writing ? tidy(text) : text}
      </ReactMarkdown>
    </div>
  );
});
