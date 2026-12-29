// Reads slide paragraphs and speaker notes from local PowerPoint package parts.
import type JSZip from "jszip";
import { ReadError, type Reading } from "./read";

const PRESENTATION = "ppt/presentation.xml";
const ARCHIVE_ROOT = new URL("https://presentation.invalid/");
const OFFICE_RELATIONSHIPS = [
  "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
  "http://purl.oclc.org/ooxml/officeDocument/relationships",
];
const DRAWING_NAMESPACES = [
  "http://schemas.openxmlformats.org/drawingml/2006/main",
  "http://purl.oclc.org/ooxml/drawingml/main",
];

const damaged = () => new ReadError("This PowerPoint file is damaged.");

export async function readPptx(zip: JSZip, { signal }: Reading) {
  const presentation = await readPart(zip, PRESENTATION, "presentation");
  const list = [...presentation.children].find(
    (child) => child.localName === "sldIdLst",
  );
  const slides = [...(list?.children ?? [])].filter(
    (child) => child.localName === "sldId",
  );
  if (!slides.length) return { text: "", unread: [] };

  const relationships = await readPart(
    zip,
    relationshipPath(PRESENTATION),
    "Relationships",
  );
  const sections: string[] = [];
  for (const [index, slide] of slides.entries()) {
    signal.throwIfAborted();
    const id = OFFICE_RELATIONSHIPS.map((ns) =>
      slide.getAttributeNS(ns, "id"),
    ).find(Boolean);
    const relationship = [...relationships.children].find(
      (child) => child.getAttribute("Id") === id && hasType(child, "slide"),
    );
    if (!relationship) throw damaged();

    const path = relatedPart(PRESENTATION, relationship);
    const content = paragraphs(await readPart(zip, path, "sld"));
    const notes = await speakerNotes(zip, path);
    if (content || notes) {
      sections.push(
        [`Slide ${index + 1}`, content, notes && `\nSpeaker notes:\n${notes}`]
          .filter(Boolean)
          .join("\n"),
      );
    }
  }

  return { text: sections.join("\n\n"), unread: [] };
}

async function readPart(zip: JSZip, path: string, root: string) {
  const xml = await zip
    .file(path)
    ?.async("string")
    .catch(() => null);
  if (!xml) throw damaged();
  const document = new DOMParser().parseFromString(xml, "application/xml");
  if (
    document.documentElement.localName !== root ||
    document.getElementsByTagNameNS("*", "parsererror").length
  ) {
    throw damaged();
  }
  return document.documentElement;
}

function relationshipPath(part: string) {
  const slash = part.lastIndexOf("/") + 1;
  return `${part.slice(0, slash)}_rels/${part.slice(slash)}.rels`;
}

function hasType(relationship: Element, type: string) {
  return OFFICE_RELATIONSHIPS.some(
    (ns) => relationship.getAttribute("Type") === `${ns}/${type}`,
  );
}

function relatedPart(source: string, relationship: Element) {
  const target = relationship.getAttribute("Target");
  if (!target || relationship.getAttribute("TargetMode") === "External") {
    throw damaged();
  }

  // Resolve the package URI in memory. We only ever read paths from the ZIP.
  try {
    const base = source.split("/").map(encodeURIComponent).join("/");
    const url = new URL(target, new URL(base, ARCHIVE_ROOT));
    if (url.origin === ARCHIVE_ROOT.origin && !url.search && !url.hash) {
      return decodeURIComponent(url.pathname.slice(1));
    }
  } catch {
    // Malformed part URI.
  }
  throw damaged();
}

async function speakerNotes(zip: JSZip, slidePath: string) {
  const path = relationshipPath(slidePath);
  if (!zip.file(path)) return "";
  const relationships = await readPart(zip, path, "Relationships");
  const relationship = [...relationships.children].find((child) =>
    hasType(child, "notesSlide"),
  );
  if (!relationship) return "";

  const root = await readPart(
    zip,
    relatedPart(slidePath, relationship),
    "notes",
  );
  return [...root.getElementsByTagNameNS(root.namespaceURI, "sp")]
    .filter((shape) => {
      const placeholder = shape.getElementsByTagNameNS(
        root.namespaceURI,
        "ph",
      )[0];
      const type = placeholder?.getAttribute("type");
      // Notes masters can include slide numbers, dates, and other boilerplate.
      return !type || type === "body";
    })
    .map(paragraphs)
    .filter(Boolean)
    .join("\n");
}

function paragraphs(part: Element) {
  return [...part.getElementsByTagNameNS("*", "p")]
    .filter((p) => DRAWING_NAMESPACES.some((ns) => ns === p.namespaceURI))
    .map((p) =>
      [...p.children]
        .map((child) =>
          child.localName === "br"
            ? "\n"
            : [...child.getElementsByTagNameNS(p.namespaceURI, "t")]
                .map((text) => text.textContent)
                .join(""),
        )
        .join("")
        .trim(),
    )
    .filter(Boolean)
    .join("\n");
}
