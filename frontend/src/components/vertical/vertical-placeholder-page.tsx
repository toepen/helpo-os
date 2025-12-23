type VerticalPlaceholderPageProps = {
  title: string;
  description?: string;
};

export const VerticalPlaceholderPage = ({ title, description }: VerticalPlaceholderPageProps) => {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
      <h2 className="text-2xl font-bold text-slate-900">{title}</h2>
      <p className="mt-2 text-sm text-slate-500">
        {description || "Dieser Bereich wird gerade für deine Branche vorbereitet."}
      </p>
    </div>
  );
};
