import { ReviewAllSwitch } from "@/components/settings/review-all-switch";

export default function SettingsPage() {
  return (
    <section className="flex max-w-xl flex-col gap-6">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <ReviewAllSwitch />
    </section>
  );
}
