import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export const HomePage = () => {
  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 text-white flex items-center justify-center px-4">
      <Card className="w-full max-w-3xl bg-white/5 border border-white/10 shadow-2xl">
        <CardHeader className="text-center space-y-3">
          <p className="text-sm uppercase tracking-[0.2em] text-slate-300">GastroDirect</p>
          <CardTitle className="text-3xl md:text-4xl font-black tracking-tight">
            Digitaler Kellner & Admin-Konsole
          </CardTitle>
          <p className="text-slate-300 text-sm md:text-base">
            WhatsApp Bestellungen, Küche-Kanban, Marketing-Blasts. Starte kostenlos in unter 1 Minute.
          </p>
        </CardHeader>
        <CardContent className="flex flex-col md:flex-row items-center gap-4 md:gap-6 justify-center pb-8">
          <Button asChild size="lg" className="w-full md:w-auto px-8">
            <Link to="/onboarding">Jetzt registrieren</Link>
          </Button>
          <Button asChild variant="outline" size="lg" className="w-full md:w-auto px-8 border-white/40 text-white hover:text-slate-900">
            <Link to="/login">Ich habe schon ein Konto</Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
};
