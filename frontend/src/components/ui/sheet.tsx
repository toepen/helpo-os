import * as React from "react";
import { cn } from "@/lib/utils";

type SheetProps = {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  children: React.ReactNode;
};

const SheetContext = React.createContext<{ open: boolean; setOpen: (o: boolean) => void } | null>(null);

export const Sheet = ({ open = false, onOpenChange, children }: SheetProps) => {
  const [internalOpen, setInternalOpen] = React.useState(open);
  const setOpen = (val: boolean) => {
    setInternalOpen(val);
    onOpenChange?.(val);
  };
  React.useEffect(() => setInternalOpen(open), [open]);
  return <SheetContext.Provider value={{ open: internalOpen, setOpen }}>{children}</SheetContext.Provider>;
};

export const SheetTrigger = ({ asChild, children }: { asChild?: boolean; children: React.ReactNode }) => {
  const ctx = React.useContext(SheetContext);
  if (!ctx) return null;
  const child = React.isValidElement(children)
    ? React.cloneElement(children as any, { onClick: () => ctx.setOpen(true) })
    : children;
  return asChild ? child : <button onClick={() => ctx.setOpen(true)}>{children}</button>;
};

export const SheetContent = ({
  side = "left",
  className,
  children,
}: {
  side?: "left" | "right";
  className?: string;
  children: React.ReactNode;
}) => {
  const ctx = React.useContext(SheetContext);
  if (!ctx) return null;
  if (!ctx.open) return null;
  return (
    <div className="fixed inset-0 z-50 flex">
      <div className="flex-1 bg-black/40" onClick={() => ctx.setOpen(false)} />
      <div
        className={cn(
          "w-72 max-w-sm bg-white h-full shadow-xl transition-transform",
          side === "left" ? "order-first" : "order-last",
          className,
        )}
      >
        {children}
      </div>
    </div>
  );
};
