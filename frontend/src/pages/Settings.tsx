import { useState } from "react";
import { KeyRound, Save } from "lucide-react";
import { api } from "../api/client";
import type { SystemSetting } from "../api/types";
import { Button, Card, Field, Input, Loading, PageHeader, Toggle } from "../components/ui";
import { useAsync, useAuth, useToast } from "../context/app";

function SettingRow({ s, writable, onSaved }: { s: SystemSetting; writable: boolean; onSaved: () => void }) {
  const toast = useToast();
  const [value, setValue] = useState<string>(s.value === null || s.value === undefined ? "" : String(s.value));
  const isBool = typeof s.value === "boolean";
  const isNumberKey = /interval|batch|delay/.test(s.key);

  const save = async (raw: unknown) => {
    try {
      await api.put(`/settings/${s.key}`, { value: raw });
      toast.success("Saqlandi");
      onSaved();
    } catch (e) {
      toast.error(e);
    }
  };

  if (isBool) {
    return <Toggle checked={Boolean(s.value)} onChange={(v) => writable && save(v)} label={s.key} description={s.description ?? undefined} />;
  }
  return (
    <div className="flex flex-wrap items-end gap-3 py-2">
      <Field label={s.key} hint={s.description ?? undefined} className="min-w-[260px] flex-1">
        <Input value={value} disabled={!writable} onChange={(e) => setValue(e.target.value)} placeholder="standart (.env)" />
      </Field>
      {writable && (
        <Button
          variant="secondary"
          icon={<Save className="h-4 w-4" />}
          onClick={() => save(value === "" ? null : isNumberKey ? Number(value) : value)}
        >
          Saqlash
        </Button>
      )}
    </div>
  );
}

export default function Settings() {
  const { can, logout } = useAuth();
  const toast = useToast();
  const { data, loading, reload } = useAsync(() => api.get<SystemSetting[]>("/settings"), []);
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");

  const changePassword = async () => {
    try {
      await api.post("/auth/change-password", { current_password: cur, new_password: next });
      toast.success("Parol o'zgartirildi. Qayta kiring.");
      logout();
    } catch (e) {
      toast.error(e);
    }
  };

  return (
    <>
      <PageHeader title="Tizim sozlamalari" subtitle="Obuna monitoringi, standart qiymatlar va texnik rejim" />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Sozlamalar" className="lg:col-span-2">
          {loading || !data ? (
            <Loading />
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.map((s) => (
                <SettingRow key={s.key} s={s} writable={can("settings.write")} onSaved={reload} />
              ))}
            </div>
          )}
        </Card>
        <Card title="Parolni o'zgartirish">
          <div className="space-y-3">
            <Field label="Joriy parol">
              <Input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} />
            </Field>
            <Field label="Yangi parol" hint="Kamida 10 belgi, harf va raqam">
              <Input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
            </Field>
            <Button icon={<KeyRound className="h-4 w-4" />} onClick={changePassword} disabled={!next}>
              O'zgartirish
            </Button>
          </div>
        </Card>
      </div>
    </>
  );
}
