import LibrarySearch from "@/components/LibrarySearch";

export default function DocumentsPage() {
  return (
    <main dir="rtl" className="mx-auto max-w-4xl px-6 py-12 text-ink">
      <h1 className="font-legal text-4xl font-bold">المستندات</h1>
      <LibrarySearch section="documents" />
    </main>
  );
}
