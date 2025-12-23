import { useNavigate, useLocation } from "react-router-dom";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/use-auth";
import { Mail, Phone, ShieldCheck, Smartphone, LogIn } from "lucide-react";

export const LoginPage = () => {
  const { loginWithGoogle, loginWithEmailPassword, startPhoneLogin, confirmPhoneCode, isAwaitingSmsCode } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [phone, setPhone] = useState("");
  const [smsCode, setSmsCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const from = (location.state as any)?.from || "/dashboard";

  const handleLogin = async () => {
    try {
      setLoading(true);
      await loginWithGoogle();
      navigate(from, { replace: true });
    } catch (e: any) {
      setError(e?.message || "Login fehlgeschlagen");
    } finally {
      setLoading(false);
    }
  };

  const handleEmailLogin = async () => {
    try {
      setLoading(true);
      setError(null);
      await loginWithEmailPassword(email, password);
      navigate(from, { replace: true });
    } catch (e: any) {
      setError(e?.message || "Login fehlgeschlagen");
    } finally {
      setLoading(false);
    }
  };

  const handlePhoneLogin = async () => {
    try {
      setLoading(true);
      setError(null);
      if (!isAwaitingSmsCode) {
        await startPhoneLogin(phone);
      } else {
        await confirmPhoneCode(smsCode);
        navigate(from, { replace: true });
      }
    } catch (e: any) {
      setError(e?.message || "SMS Login fehlgeschlagen");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-100 via-white to-slate-100 px-4">
      <div className="bg-white/90 backdrop-blur p-8 rounded-2xl shadow-xl w-full max-w-xl space-y-8 border border-slate-100">
        <div className="space-y-2 text-center">
          <div className="flex items-center justify-center gap-2 text-slate-900">
            <ShieldCheck className="w-5 h-5 text-[color:var(--accent-600)]" />
            <h1 className="text-2xl font-black tracking-tight">GastroDirect Admin</h1>
          </div>
          <p className="text-sm text-slate-500">Schnell anmelden mit Google, E-Mail oder SMS-Code.</p>
        </div>

        {error ? <div className="text-sm text-red-600 bg-red-50 border border-red-100 p-3 rounded">{error}</div> : null}

        <div className="grid md:grid-cols-2 gap-6">
          {/* Google */}
          <div className="space-y-3 rounded-xl border border-slate-200 p-4 shadow-sm">
            <p className="text-xs uppercase font-semibold text-slate-500 flex items-center gap-2">
              <LogIn className="w-4 h-4" /> Google
            </p>
            <Button type="button" className="w-full gap-2" onClick={handleLogin} disabled={loading}>
              <span className="text-lg">🟢</span>
              Mit Google anmelden
            </Button>
          </div>

          {/* Email/Password */}
          <div className="space-y-3 rounded-xl border border-slate-200 p-4 shadow-sm">
            <p className="text-xs uppercase font-semibold text-slate-500 flex items-center gap-2">
              <Mail className="w-4 h-4" /> E-Mail & Passwort
            </p>
            <Input placeholder="E-Mail" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <Input placeholder="Passwort" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
            <Button type="button" className="w-full gap-2" onClick={handleEmailLogin} disabled={loading}>
              <Mail className="w-4 h-4" />
              Login mit E-Mail
            </Button>
          </div>
        </div>

        {/* Phone */}
        <div className="space-y-3 rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs uppercase font-semibold text-slate-500 flex items-center gap-2">
            <Phone className="w-4 h-4" /> Telefon (SMS)
          </p>
          <div className="grid md:grid-cols-[2fr,1fr] gap-3">
            <Input placeholder="+49..." value={phone} onChange={(e) => setPhone(e.target.value)} disabled={isAwaitingSmsCode} />
            {isAwaitingSmsCode ? (
              <Input placeholder="SMS Code" value={smsCode} onChange={(e) => setSmsCode(e.target.value)} />
            ) : (
              <div className="hidden md:block text-xs text-slate-500 self-center">Du erhältst einen 6-stelligen Code.</div>
            )}
          </div>
          <Button type="button" className="w-full gap-2" onClick={handlePhoneLogin} disabled={loading}>
            <Smartphone className="w-4 h-4" />
            {isAwaitingSmsCode ? "Code bestätigen" : "SMS Code senden"}
          </Button>
          <div id="recaptcha-container" />
        </div>
      </div>
    </div>
  );
};
