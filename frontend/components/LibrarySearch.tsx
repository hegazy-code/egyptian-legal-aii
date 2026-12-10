"use client";

import { useState, type FormEvent } from "react";
import { searchLibrary, type LibraryExcerpt, type LibrarySection } from "@/lib/api";

const HEADINGS: Record<LibrarySection, string> = {
  laws: "ابحث في النصوص القانونية",
  cases: "ابحث في الأحكام والطعون",
  "real-world": "ابحث في الأحكام والنصوص المرتبطة",
  documents: "ابحث في الصيغ والإجراءات",
};

export default function LibrarySearch({ section }: { section: LibrarySection }) {
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<LibraryExcerpt[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const term = query.trim();
    if (!term || loading) return;
    setLoading(true);
    setError("");
    setMatches(null);
    try {
      setMatches(await searchLibrary(section, term));
    } catch {
      setError("تعذّر البحث في المكتبة. حاول مرة أخرى.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="my-8 border border-sand bg-white p-5 md:p-6" aria-label={HEADINGS[section]}>
      <form onSubmit={submit}>
        <label htmlFor={`library-${section}`} className="block font-legal text-2xl font-bold">
          {HEADINGS[section]}
        </label>
        <div className="mt-3 flex flex-wrap gap-2">
          <input
            id={`library-${section}`}
            type="search"
            value={query}
            maxLength={500}
            onChange={(event) => setQuery(event.target.value)}
            className="min-w-0 flex-1 border border-sand px-3 py-2"
            required
          />
          <button type="submit" disabled={loading || !query.trim()}
            className="bg-seal px-5 py-2 font-semibold text-white disabled:opacity-50">
            بحث
          </button>
        </div>
      </form>
      {loading && <p className="mt-4 text-muted" role="status">جارٍ البحث…</p>}
      {error && <p className="mt-4 text-seal" role="alert">{error}</p>}
      {matches?.length === 0 && <p className="mt-4 text-muted" role="status">مفيش نتائج مطابقة في المكتبة المنشورة.</p>}
      {matches && matches.length > 0 && (
        <ul className="mt-4 divide-y divide-sand">
          {matches.map((item) => (
            <li key={item.id} className="py-4">
              <h3 className="font-semibold text-ink">{item.title}</h3>
              <p className="mt-2 whitespace-pre-line leading-8 text-muted">{item.text}</p>
              <a href={item.page_start && !item.source_url.includes("#")
                ? `${item.source_url}#page=${item.page_start}` : item.source_url}
                target="_blank" rel="noopener noreferrer" className="mt-2 inline-block font-semibold text-seal underline">
                {item.category === "template" ? "الأساس القانوني للنموذج" : "المصدر الأصلي"}{item.page_start ? ` · صفحة ${item.page_start}` : ""}
              </a>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
