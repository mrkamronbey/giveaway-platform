import { Button, Form, Input, InputNumber, Segmented, Skeleton, Switch } from "antd";
import { KeyRound, Moon, Sun } from "lucide-react";
import { useState } from "react";
import { useCan, useSession } from "@/entities/session";
import { api } from "@/shared/api/client";
import { useAction, useGet } from "@/shared/api/query";
import type { SystemSetting } from "@/shared/api/types";
import { usePreferences, useTheme, type Theme } from "@/shared/lib/preferences";
import { ErrorState, PageBody, Panel } from "@/shared/ui";

const NAMES: Record<string, string> = {
  membership_check_interval_minutes: "Obunani tekshirish oralig'i (daqiqa)",
  membership_check_batch_size: "Bir martada tekshiriladigan odamlar",
  registration_followup_delay: "Shartlar xabari kechikishi (soniya)",
  default_timezone: "Standart vaqt zonasi",
  default_language: "Standart til",
  prize_contact_username: "Sovg'a uchun kontakt (username)",
  winner_notify_delay: "G'olibga xabar kechikishi (soniya)",
  maintenance_mode: "Texnik ishlar rejimi",
};

function Row({ s, writable }: { s: SystemSetting; writable: boolean }) {
  const [value, setValue] = useState<unknown>(s.value ?? null);
  const save = useAction((v: unknown) => api.put(`/settings/${s.key}`, { value: v }), { success: "Saqlandi" });
  const name = NAMES[s.key] ?? s.key;
  const numeric = /interval|batch|delay/.test(s.key);
  const changed = (value === "" ? null : value) !== (s.value ?? null);
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3.5">
      <div className="min-w-0 flex-[1_1_260px]">
        <p className="m-0 font-semibold text-heading">{name}</p>
        {s.description && <p className="m-0 text-xs text-muted">{s.description}</p>}
      </div>
      {typeof s.value === "boolean" ? (
        <Switch aria-label={name} checked={s.value} disabled={!writable} loading={save.isPending} onChange={(v) => save.mutate(v)} />
      ) : (
        <div className="flex flex-[1_1_220px] gap-2 md:max-w-80">
          {numeric ? (
            <InputNumber className="w-full!" aria-label={name} min={0} disabled={!writable} placeholder="standart" value={value as number | null} onChange={setValue} />
          ) : (
            <Input aria-label={name} disabled={!writable} placeholder="standart" value={(value as string | null) ?? ""} onChange={(e) => setValue(e.target.value)} />
          )}
          {writable && (
            <Button disabled={!changed} loading={save.isPending} onClick={() => save.mutate(value === "" ? null : value)}>
              Saqlash
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

function Password() {
  const logout = useSession((s) => s.logout);
  const [form] = Form.useForm<{ current_password: string; new_password: string }>();
  const change = useAction((v: { current_password: string; new_password: string }) => api.post("/auth/change-password", v), { success: "Parol o'zgartirildi. Qayta kiring.", refresh: false, onSuccess: logout });
  return (
    <Form form={form} layout="vertical" requiredMark={false} onFinish={(v) => change.mutate({ current_password: v.current_password ?? "", new_password: v.new_password })}>
      <Form.Item name="current_password" label="Joriy parol">
        <Input.Password autoComplete="current-password" />
      </Form.Item>
      <Form.Item name="new_password" label="Yangi parol" extra="Kamida 10 belgi, harf va raqam" rules={[{ required: true, pattern: /^(?=.*\d)(?=.*\p{L}).{10,256}$/u, message: "Kamida 10 belgi, harf va raqam" }]}>
        <Input.Password autoComplete="new-password" />
      </Form.Item>
      <Button htmlType="submit" icon={<KeyRound size={16} />} loading={change.isPending}>O'zgartirish</Button>
    </Form>
  );
}

export default function Settings() {
  const writable = useCan()("settings.write");
  const theme = useTheme();
  const set = usePreferences((s) => s.set);
  const { data, error, refetch } = useGet<SystemSetting[]>("/settings");
  return (
    <PageBody>
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-3">
        <Panel className="lg:col-span-2" title="Tizim" subtitle="Obuna monitoringi, standart qiymatlar va texnik rejim">
          {error && !data ? (
            <ErrorState error={error} onRetry={() => void refetch()} />
          ) : !data ? (
            <Skeleton active />
          ) : (
            <div className="-my-3.5 divide-y divide-divider">
              {data.map((s) => (
                <Row key={`${s.key}:${String(s.value)}`} s={s} writable={writable} />
              ))}
            </div>
          )}
        </Panel>
        <div className="space-y-4">
          <Panel title="Ko'rinish" subtitle="Shu qurilmada saqlanadi">
            <Segmented<Theme>
              block
              value={theme}
              onChange={(v) => set({ theme: v })}
              options={[
                { value: "light", label: <span className="inline-flex items-center gap-2"><Sun size={15} /> Yorug'</span> },
                { value: "dark", label: <span className="inline-flex items-center gap-2"><Moon size={15} /> Qorong'i</span> },
              ]}
            />
          </Panel>
          <Panel title="Parolni o'zgartirish">
            <Password />
          </Panel>
        </div>
      </div>
    </PageBody>
  );
}
