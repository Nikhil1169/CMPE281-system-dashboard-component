// Base components in the shadcn/ui style (Radix primitives + Tailwind + cva), sized for the paper's rules:
// 16 px text, 44 px controls, plain words. Hover and press feedback on every clickable element.
import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import * as SwitchPrimitive from "@radix-ui/react-switch";
import { cva, type VariantProps } from "class-variance-authority";
import { motion } from "motion/react";
import { X } from "lucide-react";
import { cn } from "@/lib/status";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg font-medium select-none transition-[background-color,border-color,color,box-shadow,transform] duration-150 active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
  {
    variants: {
      variant: {
        primary: "bg-accent text-accent-ink hover:bg-accent-deep shadow-[0_1px_0_rgb(0_0_0/0.08)]",
        secondary: "bg-surface text-ink border border-hairline-strong hover:bg-surface-2 hover:border-ink/30",
        ghost: "text-body hover:bg-surface-2 hover:text-ink",
        danger: "bg-st-red text-white hover:brightness-95",
        link: "text-accent hover:underline underline-offset-4 px-0 h-auto",
      },
      size: { md: "h-11 px-4 text-[15px]", sm: "h-9 px-3 text-sm", lg: "h-12 px-5 text-base", icon: "h-11 w-11" },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> { asChild?: boolean }
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild, ...props }, ref) => {
  const C = asChild ? Slot : "button";
  return <C ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
});
Button.displayName = "Button";

export function Card({ className, children, ...rest }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-xl bg-surface shadow-card", className)} {...rest}>{children}</div>;
}
export function CardHeader({ title, subtitle, action, className }: { title: React.ReactNode; subtitle?: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex items-start justify-between gap-3 px-5 pt-4 pb-2", className)}>
      <div className="min-w-0">
        <h2 className="text-[15px] font-semibold text-ink tracking-tight">{title}</h2>
        {subtitle && <p className="text-sm text-muted mt-0.5">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }>(
  ({ className, invalid, ...p }, ref) => (
    <input ref={ref} aria-invalid={invalid || undefined}
      className={cn("h-11 w-full rounded-lg border bg-surface px-3 text-base text-ink placeholder:text-muted outline-none transition-[border-color,box-shadow] focus:border-accent focus:ring-3 focus:ring-accent/15",
        invalid ? "border-st-red" : "border-hairline-strong", className)} {...p} />
  ));
Input.displayName = "Input";

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(({ className, children, ...p }, ref) => (
  <select ref={ref} className={cn("h-11 rounded-lg border border-hairline-strong bg-surface px-3 pr-8 text-base text-ink outline-none focus:border-accent focus:ring-3 focus:ring-accent/15 cursor-pointer", className)} {...p}>
    {children}
  </select>
));
Select.displayName = "Select";

export function Field({ label, error, hint, children, htmlFor }: { label: string; error?: string; hint?: string; children: React.ReactNode; htmlFor?: string }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-medium text-ink">{label}</label>
      {children}
      {error ? <p className="text-sm text-st-red-ink" role="alert">{error}</p> : hint ? <p className="text-sm text-muted">{hint}</p> : null}
    </div>
  );
}

export function Switch({ checked, onCheckedChange, disabled, id, label }: { checked: boolean; onCheckedChange: (v: boolean) => void; disabled?: boolean; id?: string; label: string }) {
  return (
    <SwitchPrimitive.Root id={id} checked={checked} onCheckedChange={onCheckedChange} disabled={disabled} aria-label={label}
      className="relative h-7 w-12 shrink-0 cursor-pointer rounded-full bg-surface-3 transition-colors data-[state=checked]:bg-accent disabled:cursor-not-allowed disabled:opacity-50 border border-hairline">
      <SwitchPrimitive.Thumb className="block h-6 w-6 translate-x-0.5 rounded-full bg-white shadow transition-transform data-[state=checked]:translate-x-[21px]" />
    </SwitchPrimitive.Root>
  );
}

export function Dialog({ open, onOpenChange, title, description, children, wide }: { open: boolean; onOpenChange: (v: boolean) => void; title: string; description?: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-[1000] bg-black/40 backdrop-blur-[2px] data-[state=open]:animate-in" />
        <DialogPrimitive.Content className={cn("fixed left-1/2 top-1/2 z-[1001] w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 rounded-2xl bg-surface p-6 shadow-pop max-h-[90vh] overflow-y-auto", wide ? "max-w-2xl" : "max-w-md")}>
          <motion.div initial={{ opacity: 0, y: 8, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ duration: 0.18 }}>
            <div className="flex items-start justify-between gap-4 mb-4">
              <div>
                <DialogPrimitive.Title className="text-lg font-semibold text-ink">{title}</DialogPrimitive.Title>
                {description && <DialogPrimitive.Description className="text-sm text-muted mt-1">{description}</DialogPrimitive.Description>}
              </div>
              <DialogPrimitive.Close asChild><Button variant="ghost" size="icon" aria-label="Close"><X size={18} /></Button></DialogPrimitive.Close>
            </div>
            {children}
          </motion.div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

/** Segmented control with an animated active pill (used for Day / Week / Month and tabs). */
export function Segmented<T extends string>({ value, onChange, options, label, id }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; label: string; id: string }) {
  return (
    <div role="tablist" aria-label={label} className="inline-flex rounded-lg bg-surface-2 p-1 border border-hairline">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} onClick={() => onChange(o.value)}
          className={cn("relative h-9 rounded-md px-3.5 text-sm font-medium transition-colors cursor-pointer", value === o.value ? "text-ink" : "text-muted hover:text-ink")}>
          {value === o.value && <motion.span layoutId={`seg-${id}`} className="absolute inset-0 rounded-md bg-surface shadow-card" transition={{ type: "spring", stiffness: 500, damping: 38 }} />}
          <span className="relative">{o.label}</span>
        </button>
      ))}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton", className)} aria-hidden />;
}

export function Empty({ title, children, action }: { title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-12 px-6">
      <p className="text-base font-medium text-ink">{title}</p>
      {children && <p className="text-sm text-muted mt-1 max-w-sm">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warn" | "error"; children: React.ReactNode }) {
  const style = tone === "error" ? "bg-st-red-soft text-st-red-ink" : tone === "warn" ? "bg-st-yellow-soft text-st-yellow-ink" : "bg-accent-soft text-accent-deep";
  return <div role="status" className={cn("rounded-lg px-4 py-3 text-sm", style)}>{children}</div>;
}

export function PageHeader({ title, subtitle, actions }: { title: React.ReactNode; subtitle?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
      <div className="min-w-0">
        <h1 className="text-[28px] leading-tight font-semibold tracking-[-0.02em] text-ink">{title}</h1>
        {subtitle && <p className="text-[15px] text-muted mt-1">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
