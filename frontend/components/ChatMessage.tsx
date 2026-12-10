import type { ReactNode } from "react";
import type { ChatTurn } from "@/types";

type Answer = NonNullable<ChatTurn["answer"]>;
type Cite = Answer["relevantLegalTexts"][number];

function Label({ n, children }: { n: string; children: ReactNode }) {
  return <p className="mb-3 text-sm font-semibold text-seal">{n} · {children}</p>;
}

function hasSource(c: Cite) {
  return c.basis === "reviewed_library" && c.status === "verified" &&
    Boolean(c.sourceUrl?.startsWith("https://")) && !String(c.articleNumber ?? "").startsWith("~");
}

const TEXT_LABEL = {
  transcription: "النص القانوني",
  summary: "ملخص من المصدر",
  excerpt: "مقتطف من المصدر",
};

function Citation({ c }: { c: Cite }) {
  return (
    <div className="border-r-4 border-seal bg-paper-deep px-7 py-6">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2.5">
        <span className="text-sm font-semibold text-seal">
          {c.lawName}{c.articleNumber ? ` — مادة ${String(c.articleNumber).replace(/^~/, "")}` : ""}
        </span>
      </div>
      {c.excerpt && (
        <>
          <p className="mb-2 text-xs font-semibold text-muted">
            {TEXT_LABEL[c.textType ?? "excerpt"]}
          </p>
          <p className="whitespace-pre-wrap font-legal text-xl leading-[2]">{c.excerpt}</p>
        </>
      )}
      {c.sourceUrl && (
        <a href={c.sourceUrl} target="_blank" rel="noreferrer" className="mt-3 inline-block text-[13px] text-seal underline">
          المصدر
        </a>
      )}
    </div>
  );
}

export default function ChatMessage({ turn, pending }: { turn: ChatTurn; pending?: boolean }) {
  const { question, answer, error } = turn;
  const legalTexts = answer?.relevantLegalTexts.filter(hasSource) ?? [];
  const sources = answer?.answerSources.filter(hasSource) ?? [];
  const showExplanation = answer?.explanation && !legalTexts.some((item) => item.excerpt === answer.explanation);

  return (
    <article className="space-y-8">
      <div className="border-b-[1.5px] border-ink pb-5">
        <p className="mb-2 text-[13px] font-semibold tracking-wide text-muted">سؤالك</p>
        <h2 className="font-legal text-4xl font-bold leading-[1.5]">{question}</h2>
      </div>

      {pending && !answer && !error && (
        <p className="text-lg text-muted">جارٍ البحث في النصوص القانونية…</p>
      )}

      {error && (
        <div className="border-[1.5px] border-seal bg-white px-6 py-5 text-seal">{String(error)}</div>
      )}

      {answer && (
        <div className="space-y-10">
          {(answer.preliminaryApplication || answer.understandingOfQuestion) && (
            <section>
              <Label n="١">الخلاصة</Label>
              <p className="whitespace-pre-line text-[22px] font-medium leading-[1.9]">
                {answer.preliminaryApplication || answer.understandingOfQuestion}
              </p>
              {answer.legalDomain && answer.legalDomain !== "غير محدد" && (
                <p className="mt-2 text-sm text-muted">المجال القانوني: {answer.legalDomain}</p>
              )}
            </section>
          )}

          {legalTexts.length > 0 && (
            <section>
              <Label n="٢">النص الذي نستند إليه</Label>
              <div className="space-y-4">
                {legalTexts.map((c, i) => <Citation key={c.id ?? i} c={c} />)}
              </div>
            </section>
          )}

          {showExplanation && (
            <section>
              <Label n="٣">الشرح</Label>
              <p className="whitespace-pre-line leading-[2]">{answer.explanation}</p>
            </section>
          )}

          {answer.possibleProcedures.length > 0 && (
            <section>
              <Label n="٤">خطواتك بالترتيب</Label>
              <ol className="border-t border-[#C9C1B2]">
                {answer.possibleProcedures.map((p, i) => (
                  <li key={i} className="flex gap-5 border-b border-sand py-5">
                    <span className="w-11 shrink-0 font-legal text-4xl font-bold leading-none text-seal">
                      {(i + 1).toLocaleString("ar-EG")}
                    </span>
                    <div className="min-w-0">
                      <p className="text-lg font-semibold">{p.split("\n", 1)[0]}</p>
                      {p.includes("\n") && (
                        <p className="mt-2 whitespace-pre-line leading-8 text-muted">{p.slice(p.indexOf("\n") + 1)}</p>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            </section>
          )}

          {answer.missingInformation.length > 0 && (
            <section className="border-[1.5px] border-ink bg-white px-6 py-5">
              <p className="mb-2 text-sm font-semibold">معلومات ناقصة قد تغيّر الإجابة</p>
              <ul className="list-disc space-y-1 pr-5 text-[#3A4450]">
                {answer.missingInformation.map((m, i) => <li key={i}>{m}</li>)}
              </ul>
            </section>
          )}

          {sources.length > 0 && (
            <section>
              <Label n="٥">مصادر الإجابة</Label>
              <ul className="space-y-1 text-sm">
                {sources.map((s, i) => (
                  <li key={s.id ?? i}>
                    <a href={s.sourceUrl ?? undefined} target="_blank" rel="noreferrer" className="text-seal underline">
                      {s.lawName}{s.articleNumber ? ` — مادة ${s.articleNumber}` : ""}
                    </a>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <p className="border-t border-sand pt-4 text-[13px] leading-[1.9] text-muted">
            {answer.disclaimer} قبل أي إجراء رسمي أو إذا كانت مهلة قريبة، راجع محامياً مقيّداً بالنقابة.
          </p>
        </div>
      )}
    </article>
  );
}