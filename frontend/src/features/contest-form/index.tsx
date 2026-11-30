import { Button, DatePicker, Form, Input, InputNumber, Modal, Select, Switch, Upload } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { ImageUp } from "lucide-react";
import { useState } from "react";
import { api } from "@/shared/api/client";
import { useAction } from "@/shared/api/query";
import type { Contest } from "@/shared/api/types";
import { TIMEZONES, toLocalInput } from "@/shared/lib/format";

const RULES = [
  ["allow_pre_registration", "Oldindan ro'yxatdan o'tish", "Konkurs boshlanishidan oldin ro'yxatdan o'tishga ruxsat", false],
  ["show_countdown", "Teskari sanoqni ko'rsatish", "Boshlanmagan konkurs uchun qolgan vaqt", true],
  ["freeze_on_end", "Yakunda muzlatish", "Konkurs tugagach referallar o'zgarmaydi", true],
  ["restore_referrals_on_rejoin", "Qayta obunada tiklash", "Do'st kanalga qaytsa taklif qayta hisoblanadi", true],
  ["require_subscription_for_eligibility", "Da'vogar ham obuna bo'lishi shart", "Kanaldan chiqqan ishtirokchi g'olib bo'la olmaydi", true],
  ["unique_phone", "Telefon raqami yagona", "Bitta raqam bilan faqat bitta ishtirokchi", true],
  ["allow_foreign_contact", "Boshqa odam kontaktiga ruxsat", "Tavsiya etilmaydi: soxta takliflarga yo'l ochadi", false],
] as const;

type RuleKey = (typeof RULES)[number][0];
type Values = { title: string; description?: string; rules_text?: string; start_at: Dayjs | null; end_at: Dayjs | null; timezone: string; min_referrals: number; winners_count: number } & Record<RuleKey, boolean>;

// The picker works in wall-clock time; the backend interprets it in the contest timezone.
const toPicker = (iso: string | null, tz: string) => (iso ? dayjs(toLocalInput(iso, tz)) : null);
const fromPicker = (d: Dayjs | null) => (d ? d.locale("en").format("YYYY-MM-DDTHH:mm:00") : null);

function initialValues(c: Contest | null): Values {
  const rules = Object.fromEntries(RULES.map(([key, , , def]) => [key, c ? c[key] : def])) as Record<RuleKey, boolean>;
  return {
    title: c?.title ?? "",
    description: c?.description ?? "",
    rules_text: c?.rules_text ?? "",
    timezone: c?.timezone ?? "Asia/Tashkent",
    start_at: c ? toPicker(c.start_at, c.timezone) : null,
    end_at: c ? toPicker(c.end_at, c.timezone) : null,
    min_referrals: c?.min_referrals ?? 10,
    winners_count: c?.winners_count ?? 1,
    ...rules,
  };
}

export function ContestForm({ contest, onClose, onSaved }: { contest: Contest | null; onClose: () => void; onSaved: (c: Contest) => void }) {
  const [form] = Form.useForm<Values>();
  const [banner, setBanner] = useState<File | null>(null);
  // Remembered so that a failed banner upload does not create a second contest on retry.
  const [savedId, setSavedId] = useState<number | null>(contest?.id ?? null);
  const save = useAction(
    async (v: Values) => {
      const body = { ...v, description: v.description || null, rules_text: v.rules_text || null, start_at: fromPicker(v.start_at), end_at: fromPicker(v.end_at) };
      let saved = savedId ? await api.patch<Contest>(`/contests/${savedId}`, body) : await api.post<Contest>("/contests", body);
      setSavedId(saved.id);
      if (banner) {
        const fd = new FormData();
        fd.append("file", banner);
        saved = await api.post<Contest>(`/contests/${saved.id}/banner`, fd);
      }
      return saved;
    },
    { success: "Saqlandi", onSuccess: onSaved },
  );

  return (
    <Modal
      open
      centered
      width={880}
      title={contest ? "Konkursni tahrirlash" : "Yangi konkurs"}
      onCancel={onClose}
      onOk={() => form.submit()}
      okText="Saqlash"
      confirmLoading={save.isPending}
      mask={{ closable: false }}
      styles={{ body: { maxHeight: "calc(100dvh - 190px)", overflowY: "auto", overflowX: "hidden" } }}
    >
      <Form form={form} layout="vertical" initialValues={initialValues(contest)} onFinish={(v) => save.mutate(v)} requiredMark={false}>
        <div className="grid gap-x-6 md:grid-cols-2">
          <div>
            <Form.Item name="title" label="Nomi" rules={[{ required: true, min: 2, max: 255, whitespace: true, message: "2–255 belgi kiriting" }]}>
              <Input placeholder="Yangi yil konkursi" />
            </Form.Item>
            <Form.Item name="description" label="Tavsif">
              <Input.TextArea rows={2} maxLength={5000} />
            </Form.Item>
            <Form.Item name="rules_text" label="Qoidalar matni" extra="Bo'sh bo'lsa standart matn. O'zgaruvchilar: {minimum_referrals}, {contest_title}…">
              <Input.TextArea rows={4} maxLength={5000} />
            </Form.Item>
            <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
              <Form.Item name="start_at" label="Boshlanish">
                <DatePicker showTime={{ format: "HH:mm" }} format="DD.MM.YYYY HH:mm" className="w-full" inputReadOnly />
              </Form.Item>
              <Form.Item
                name="end_at"
                label="Tugash"
                dependencies={["start_at"]}
                rules={[({ getFieldValue }) => ({ validator: (_, v: Dayjs | null) => (v && getFieldValue("start_at") && !v.isAfter(getFieldValue("start_at")) ? Promise.reject(new Error("Boshlanishdan keyin bo'lsin")) : Promise.resolve()) })]}
              >
                <DatePicker showTime={{ format: "HH:mm" }} format="DD.MM.YYYY HH:mm" className="w-full" inputReadOnly />
              </Form.Item>
            </div>
            <div className="grid grid-cols-2 gap-x-3 sm:grid-cols-3">
              <Form.Item name="timezone" label="Vaqt zonasi" className="col-span-2 sm:col-span-1">
                <Select options={[...new Set([...TIMEZONES, ...(contest ? [contest.timezone] : [])])].map((tz) => ({ value: tz, label: tz }))} />
              </Form.Item>
              <Form.Item name="min_referrals" label="Min. taklif" rules={[{ required: true, message: "Kiriting" }]}>
                <InputNumber min={0} max={100000} precision={0} className="w-full!" />
              </Form.Item>
              <Form.Item name="winners_count" label="G'oliblar" rules={[{ required: true, message: "Kiriting" }]}>
                <InputNumber min={1} max={1000} precision={0} className="w-full!" />
              </Form.Item>
            </div>
            <Form.Item label="Banner (PNG, JPG, WEBP, ≤5 MB)">
              <Upload
                accept="image/png,image/jpeg,image/webp"
                maxCount={1}
                beforeUpload={(file) => {
                  setBanner(file);
                  return false;
                }}
                onRemove={() => setBanner(null)}
              >
                <Button icon={<ImageUp size={16} />}>{contest?.banner_url ? "Almashtirish" : "Rasm tanlash"}</Button>
              </Upload>
            </Form.Item>
          </div>
          <div className="h-fit divide-y divide-divider rounded-2xl border border-border px-4">
            {RULES.map(([key, label, hint]) => (
              <label key={key} className="flex cursor-pointer items-center justify-between gap-4 py-3">
                <span>
                  <span className="block font-semibold text-heading">{label}</span>
                  <span className="block text-xs text-muted">{hint}</span>
                </span>
                <Form.Item name={key} valuePropName="checked" noStyle>
                  <Switch aria-label={label} />
                </Form.Item>
              </label>
            ))}
          </div>
        </div>
      </Form>
    </Modal>
  );
}
