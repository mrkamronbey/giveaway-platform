import { Alert, Button, Form, Input } from "antd";
import { LockKeyhole, UserRound } from "lucide-react";
import { useState } from "react";
import { Navigate } from "react-router";
import { AuthLayout } from "@/app/layouts/AuthLayout";
import { useSession } from "@/entities/session";
import { errorText } from "@/shared/api/query";

export default function Login() {
  const { admin, login } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (admin) return <Navigate to="/" replace />;
  const submit = async (v: { username: string; password: string }) => {
    setBusy(true);
    setError(null);
    try {
      await login(v.username.trim(), v.password);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <AuthLayout>
      <Form layout="vertical" requiredMark={false} size="large" onFinish={(v) => void submit(v)}>
        <Form.Item name="username" label="Login" rules={[{ required: true, whitespace: true, message: "Loginni kiriting" }]}>
          <Input autoFocus autoComplete="username" autoCapitalize="none" prefix={<UserRound size={17} className="text-faint" />} />
        </Form.Item>
        <Form.Item name="password" label="Parol" rules={[{ required: true, message: "Parolni kiriting" }]}>
          <Input.Password autoComplete="current-password" prefix={<LockKeyhole size={17} className="text-faint" />} />
        </Form.Item>
        {error && <Alert className="mb-4!" type="error" showIcon title={error} />}
        <Button block type="primary" htmlType="submit" loading={busy}>Kirish</Button>
      </Form>
    </AuthLayout>
  );
}
