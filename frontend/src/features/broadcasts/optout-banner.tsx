export const OptOutBanner = () => (
  <div className="text-xs text-slate-500 bg-slate-50 border border-slate-200 rounded-md p-3">
    Jede Marketing-Kampagne muss einen Abmelden-Button enthalten. Nutzer klicken → wir setzen <code>marketing_opt_in=false</code> und cachen die Opt-Outs (30 Tage). Wenn Opt-Out aktiv ist, die Nachricht wird nicht gesendet.
  </div>
);
