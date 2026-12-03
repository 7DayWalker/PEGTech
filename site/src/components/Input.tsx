/** Shared input components — frosted glass styling with explicit label associations. */
import { forwardRef, useId } from "react";

type InputBaseProps = React.ComponentProps<"input"> & {
  label?: string;
  error?: string;
};

export const Input = forwardRef<HTMLInputElement, InputBaseProps>(
  ({ className, label, error, id, "aria-describedby": ariaDescribedBy, ...props }, ref) => {
    const generatedId = useId();
    const fieldId = id || generatedId;
    const errorId = error ? `${fieldId}-error` : undefined;
    const describedBy = [ariaDescribedBy, errorId].filter(Boolean).join(" ") || undefined;
    return (
      <div className="space-y-1.5">
        {label && <label className="label-base" htmlFor={fieldId}>{label}</label>}
        <input
          ref={ref}
          id={fieldId}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={`block w-full rounded-2xl border bg-white/[0.03] backdrop-blur-md px-4 py-3 text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-gemini-purple/50 focus:border-transparent transition-all duration-200 ${
            error ? "border-red-500/30 focus:ring-red-500" : "border-white/10"
          } ${className || ""}`}
          {...props}
        />
        {error && <p id={errorId} className="text-xs text-red-400" role="alert">{error}</p>}
      </div>
    );
  }
);

Input.displayName = "Input";

type SelectProps = React.ComponentProps<"select"> & {
  label?: string;
  error?: string;
};

export const Select = forwardRef<HTMLSelectElement, SelectProps>(
  ({ className, label, error, id, "aria-describedby": ariaDescribedBy, children, ...props }, ref) => {
    const generatedId = useId();
    const fieldId = id || generatedId;
    const errorId = error ? `${fieldId}-error` : undefined;
    const describedBy = [ariaDescribedBy, errorId].filter(Boolean).join(" ") || undefined;
    return (
      <div className="space-y-1.5">
        {label && <label className="label-base" htmlFor={fieldId}>{label}</label>}
        <select
          ref={ref}
          id={fieldId}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={`block w-full rounded-2xl border bg-dark-800 backdrop-blur-md px-4 py-3 text-slate-100 focus:outline-none focus:ring-2 focus:ring-gemini-purple/50 focus:border-transparent transition-all duration-200 ${
            error ? "border-red-500/30 focus:ring-red-500" : "border-white/10"
          } ${className || ""}`}
          {...props}
        >
          {children}
        </select>
        {error && <p id={errorId} className="text-xs text-red-400" role="alert">{error}</p>}
      </div>
    );
  }
);

Select.displayName = "Select";

type TextareaProps = React.ComponentProps<"textarea"> & {
  label?: string;
  error?: string;
};

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, label, error, id, "aria-describedby": ariaDescribedBy, ...props }, ref) => {
    const generatedId = useId();
    const fieldId = id || generatedId;
    const errorId = error ? `${fieldId}-error` : undefined;
    const describedBy = [ariaDescribedBy, errorId].filter(Boolean).join(" ") || undefined;
    return (
      <div className="space-y-1.5">
        {label && <label className="label-base" htmlFor={fieldId}>{label}</label>}
        <textarea
          ref={ref}
          id={fieldId}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={`block w-full rounded-2xl border bg-white/[0.03] backdrop-blur-md px-4 py-3 text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-gemini-purple/50 focus:border-transparent transition-all duration-200 ${
            error ? "border-red-500/30 focus:ring-red-500" : "border-white/10"
          } ${className || ""}`}
          {...props}
        />
        {error && <p id={errorId} className="text-xs text-red-400" role="alert">{error}</p>}
      </div>
    );
  }
);

Textarea.displayName = "Textarea";
