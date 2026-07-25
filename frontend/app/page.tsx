import ChatWindow from "@/components/ChatWindow";
import LeadForm from "@/components/LeadForm";

export default function Home() {
  return (
    <main className="min-h-screen flex flex-col">
      <header className="border-b border-neutral-200 bg-white px-4 py-4 sm:px-8">
        <div className="mx-auto flex max-w-6xl items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-maroon text-gold font-display font-semibold">
            A
          </div>
          <div>
            <h1 className="font-display text-lg text-maroon leading-tight">Tư vấn tuyển sinh ASU</h1>
            <p className="text-xs text-neutral-500">Arizona State University · Dành cho học sinh, phụ huynh Việt Nam</p>
          </div>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-6 sm:px-8 lg:flex-row">
        <section className="flex-1 rounded-2xl border border-neutral-200 bg-white shadow-sm overflow-hidden lg:min-h-[70vh]">
          <ChatWindow />
        </section>

        <aside className="lg:w-80 lg:shrink-0">
          <LeadForm />
        </aside>
      </div>
    </main>
  );
}
