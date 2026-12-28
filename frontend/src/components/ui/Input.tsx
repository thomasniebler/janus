import React from 'react';
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import { HelpTip } from './HelpTip';

function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const FieldLabel: React.FC<{ htmlFor: string; label: string; help?: React.ReactNode }> = ({ htmlFor, label, help }) => {
  const text = (
    <label htmlFor={htmlFor} className="text-xs font-bold text-gray-400 dark:text-gray-500 uppercase tracking-wider ml-1">
      {label}
    </label>
  );
  if (!help) return text;
  return (
    <div className="flex items-center">
      {text}
      <HelpTip label={label}>{help}</HelpTip>
    </div>
  );
};

interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  /** Short explanation behind a question mark beside the label. */
  help?: React.ReactNode;
  error?: string;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ label, help, error, className, id, ...props }, ref) => {
    const generatedId = React.useId();
    const inputId = id ?? generatedId;
    return (
      <div className="space-y-1.5 w-full">
        {label && <FieldLabel htmlFor={inputId} label={label} help={help} />}
        <input
          id={inputId}
          ref={ref}
          className={cn(
            "block w-full px-4 py-2.5 bg-gray-50 dark:bg-dark-bg border border-gray-200 dark:border-gray-700 rounded-xl focus:ring-2 focus:ring-primary/20 focus:border-primary outline-none text-sm transition-all placeholder:text-gray-400 dark:placeholder:text-gray-600",
            error && "border-red-500 focus:ring-red-500/20 focus:border-red-500",
            className
          )}
          {...props}
        />
        {error && <p className="text-[10px] font-bold text-red-500 ml-1 uppercase">{error}</p>}
      </div>
    );
  }
);

interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  /** Short explanation behind a question mark beside the label. */
  help?: React.ReactNode;
  error?: string;
}

export const Select = React.forwardRef<HTMLSelectElement, SelectProps>(
  ({ label, help, error, children, className, id, ...props }, ref) => {
    const generatedId = React.useId();
    const selectId = id ?? generatedId;
    return (
      <div className="space-y-1.5 w-full">
        {label && <FieldLabel htmlFor={selectId} label={label} help={help} />}
        <select
          id={selectId}
          ref={ref}
          className={cn(
            "block w-full px-4 py-2.5 bg-gray-50 dark:bg-dark-bg border border-gray-200 dark:border-gray-700 rounded-xl focus:ring-2 focus:ring-primary/20 focus:border-primary outline-none text-sm transition-all appearance-none",
            error && "border-red-500 focus:ring-red-500/20 focus:border-red-500",
            className
          )}
          {...props}
        >
          {children}
        </select>
        {error && <p className="text-[10px] font-bold text-red-500 ml-1 uppercase">{error}</p>}
      </div>
    );
  }
);
