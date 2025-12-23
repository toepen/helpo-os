import type { ReactNode } from "react";

type PageToolbarProps = {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  filters?: ReactNode;
};

export const PageToolbar = ({ title, subtitle, actions, filters }: PageToolbarProps) => (
  <div className="mb-4 space-y-2">
    <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
      <div>
        <h1 className="text-base font-medium text-slate-900">{title}</h1>
        {subtitle ? <p className="text-sm text-slate-500">{subtitle}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
    </div>
    {filters ? <div className="flex flex-wrap gap-2">{filters}</div> : null}
  </div>
);
