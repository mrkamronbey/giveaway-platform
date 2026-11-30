import { Form, Input, Modal, Select, Switch } from "antd";
import { api } from "@/shared/api/client";
import { useAction } from "@/shared/api/query";
import type { Admin, Role } from "@/shared/api/types";

interface Values {
  username: string;
  full_name?: string;
  telegram_id?: string;
  password?: string;
  role: string;
  is_active: boolean;
}

export function AdminForm({ admin, roles, onClose }: { admin: Admin | null; roles: Role[]; onClose: () => void }) {
  const [form] = Form.useForm<Values>();
  const save = useAction(
    (v: Values) => {
      const common = { full_name: v.full_name || null, telegram_id: v.telegram_id ? Number(v.telegram_id) : null, role: v.role };
      return admin
        ? api.patch(`/admins/${admin.id}`, { ...common, is_active: v.is_active, ...(v.password ? { password: v.password } : {}) })
        : api.post("/admins", { ...common, username: v.username.trim(), password: v.password || null });
    },
    { success: "Saqlandi", onSuccess: onClose },
  );
  return (
    <Modal open centered title={admin ? `Admin: ${admin.username}` : "Yangi admin"} onCancel={onClose} onOk={() => form.submit()} okText="Saqlash" confirmLoading={save.isPending}>
      <Form
        form={form}
        layout="vertical"
        requiredMark={false}
        initialValues={{ username: "", full_name: admin?.full_name ?? "", telegram_id: admin?.telegram_id?.toString() ?? "", role: admin?.role ?? "admin", is_active: admin?.is_active ?? true }}
        onFinish={(v) => save.mutate(v)}
      >
        {!admin && (
          <Form.Item name="username" label="Login" rules={[{ required: true, pattern: /^[a-zA-Z0-9_.-]{3,64}$/, message: "3–64 ta: lotin harf, raqam, _ . -" }]}>
            <Input autoComplete="off" placeholder="admin2" />
          </Form.Item>
        )}
        <Form.Item name="full_name" label="To'liq ism">
          <Input maxLength={128} />
        </Form.Item>
        <Form.Item name="telegram_id" label="Telegram ID" extra="Web App orqali kirish uchun. @userinfobot dan bilib olish mumkin." rules={[{ pattern: /^\d{1,15}$/, message: "Faqat raqam" }]}>
          <Input inputMode="numeric" placeholder="123456789" />
        </Form.Item>
        <Form.Item
          name="password"
          label={admin ? "Yangi parol (ixtiyoriy)" : "Parol"}
          extra="Kamida 10 belgi, harf va raqam"
          rules={[{ pattern: /^(?=.*\d)(?=.*\p{L}).{10,256}$/u, message: "Kamida 10 belgi, harf va raqam" }]}
        >
          <Input.Password autoComplete="new-password" />
        </Form.Item>
        <Form.Item name="role" label="Rol">
          <Select options={roles.map((r) => ({ value: r.name, label: r.title }))} />
        </Form.Item>
        {admin && (
          <Form.Item name="is_active" label="Faol" valuePropName="checked">
            <Switch />
          </Form.Item>
        )}
      </Form>
    </Modal>
  );
}
