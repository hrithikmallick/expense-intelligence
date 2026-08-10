import React, { useEffect, useId, useRef } from "react";
import { AlertCircle, Check, Loader2, X } from "lucide-react";

/* Shared primitives. Every screen composes these so spacing, radius, focus rings,
   and colour tones stay identical across the app. */

export function PageContainer({ children }) {
  return <div className="page">{children}</div>;
}

export function PageHeader({ eyebrow, title, description, actions }) {
  return (
    <header className="pageHeader">
      <div className="pageHeaderText">
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        {description && <p className="muted">{description}</p>}
      </div>
      {actions && <div className="pageHeaderActions">{actions}</div>}
    </header>
  );
}

export function Card({ title, description, icon: Icon, actions, children, className = "", ...rest }) {
  const hasHead = title || actions;
  return (
    <section className={`card ${className}`} {...rest}>
      {hasHead && (
        <div className="cardHead">
          <div className="cardHeadText">
            {title && (
              <h2>
                {Icon && <Icon size={16} aria-hidden="true" />}
                {title}
              </h2>
            )}
            {description && <p className="muted small">{description}</p>}
          </div>
          {actions && <div className="cardActions">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function StatCard({ icon: Icon, label, value, delta, tone = "neutral" }) {
  return (
    <article className="statCard">
      <div className={`statIcon tone-${tone}`}>{Icon && <Icon size={18} aria-hidden="true" />}</div>
      <p className="statLabel">{label}</p>
      <p className="statValue">{value}</p>
      {delta && <p className={`statDelta tone-${tone}`}>{delta}</p>}
    </article>
  );
}

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  icon: Icon,
  iconOnly = false,
  children,
  className = "",
  disabled,
  ...rest
}) {
  return (
    <button
      className={`btn btn-${variant} btn-${size} ${iconOnly ? "btn-icon" : ""} ${className}`}
      disabled={disabled || loading}
      {...rest}
    >
      {loading ? (
        <Loader2 size={16} className="spin" aria-hidden="true" />
      ) : (
        Icon && <Icon size={16} aria-hidden="true" />
      )}
      {!iconOnly && <span>{children}</span>}
    </button>
  );
}

function FieldShell({ id, label, hint, error, required, optional, children }) {
  return (
    <div className={`field ${error ? "hasError" : ""}`}>
      {label && (
        <label htmlFor={id}>
          {label}
          {required && <span className="req" aria-hidden="true"> *</span>}
          {optional && <span className="opt"> (optional)</span>}
        </label>
      )}
      {children}
      {error ? (
        <p className="fieldError" id={`${id}-error`} role="alert">
          <AlertCircle size={13} aria-hidden="true" /> {error}
        </p>
      ) : (
        hint && <p className="fieldHint" id={`${id}-hint`}>{hint}</p>
      )}
    </div>
  );
}

export function Input({ label, hint, error, required, optional, className = "", ...rest }) {
  const auto = useId();
  const id = rest.id || auto;
  return (
    <FieldShell {...{ id, label, hint, error, required, optional }}>
      <input
        id={id}
        className={`control ${className}`}
        aria-invalid={error ? "true" : undefined}
        aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
        required={required}
        {...rest}
      />
    </FieldShell>
  );
}

export function Select({ label, hint, error, required, optional, options = [], className = "", ...rest }) {
  const auto = useId();
  const id = rest.id || auto;
  return (
    <FieldShell {...{ id, label, hint, error, required, optional }}>
      <select
        id={id}
        className={`control ${className}`}
        aria-invalid={error ? "true" : undefined}
        aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
        {...rest}
      >
        {options.map((option) => (
          <option key={option} value={option}>{option}</option>
        ))}
      </select>
    </FieldShell>
  );
}

export function FormSection({ title, description, children }) {
  return (
    <div className="formSection">
      {title && <h3>{title}</h3>}
      {description && <p className="muted small">{description}</p>}
      <div className="formGrid">{children}</div>
    </div>
  );
}

export function Segmented({ options, value, onChange, label }) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          className={value === option.value ? "segment active" : "segment"}
          aria-pressed={value === option.value}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function Stepper({ steps, current }) {
  return (
    <ol className="stepper">
      {steps.map((step, index) => {
        const state = index < current ? "done" : index === current ? "active" : "todo";
        return (
          <li key={step} className={`step ${state}`}>
            <span className="stepDot" aria-hidden="true">
              {state === "done" ? <Check size={13} /> : index + 1}
            </span>
            <span className="stepLabel">{step}</span>
          </li>
        );
      })}
    </ol>
  );
}

const TONES = {
  success: "Completed",
  warning: "Pending",
  danger: "Failed",
  neutral: "Draft",
  info: "Active",
};

export function StatusBadge({ tone = "neutral", children }) {
  return <span className={`badge tone-${tone}`}>{children ?? TONES[tone]}</span>;
}

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="emptyState">
      {Icon && <div className="emptyIcon"><Icon size={22} aria-hidden="true" /></div>}
      <p className="emptyTitle">{title}</p>
      {description && <p className="muted small">{description}</p>}
      {action}
    </div>
  );
}

export function Skeleton({ width = "100%", height = 14, radius = 8 }) {
  return <span className="skeleton" style={{ width, height, borderRadius: radius }} />;
}

export function SkeletonStats({ count = 4 }) {
  return (
    <div className="statGrid">
      {Array.from({ length: count }, (_, index) => (
        <article className="statCard" key={index}>
          <Skeleton width={36} height={36} radius={10} />
          <Skeleton width="55%" />
          <Skeleton width="75%" height={26} />
        </article>
      ))}
    </div>
  );
}

export function SkeletonRows({ count = 5 }) {
  return (
    <div className="skeletonRows">
      {Array.from({ length: count }, (_, index) => (
        <div className="skeletonRow" key={index}>
          <Skeleton width="18%" />
          <Skeleton width="34%" />
          <Skeleton width="22%" />
          <Skeleton width="14%" />
        </div>
      ))}
    </div>
  );
}

/* Modal doubles as the mobile navigation drawer via placement="left". */
export function Modal({ open, title, description, onClose, children, footer, placement = "center", labelledBy }) {
  const panel = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    function onKey(event) {
      if (event.key === "Escape") onClose?.();
    }
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    panel.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className={`overlay place-${placement}`} onMouseDown={(event) => event.target === event.currentTarget && onClose?.()}>
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={labelledBy ? undefined : title}
        aria-labelledby={labelledBy}
        tabIndex={-1}
        ref={panel}
      >
        {(title || onClose) && (
          <div className="modalHead">
            <div>
              {title && <h2>{title}</h2>}
              {description && <p className="muted small">{description}</p>}
            </div>
            {onClose && (
              <Button variant="ghost" size="sm" icon={X} iconOnly onClick={onClose} aria-label="Close" />
            )}
          </div>
        )}
        <div className="modalBody">{children}</div>
        {footer && <div className="modalFoot">{footer}</div>}
      </div>
    </div>
  );
}
