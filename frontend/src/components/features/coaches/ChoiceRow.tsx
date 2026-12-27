import React, { useId } from 'react';

interface ChoiceRowProps<Value extends string> {
  label: string;
  options: ReadonlyArray<readonly [Value, string]>;
  value: Value | null;
  onChange: (value: Value) => void;
}

/** One question answered with a tap: a row of large buttons, of which one is chosen. */
export const ChoiceRow = <Value extends string>({ label, options, value, onChange }: ChoiceRowProps<Value>): React.ReactElement => {
  const name = useId();
  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-semibold">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map(([option, text]) => (
          <label
            key={option}
            className="relative inline-flex min-h-11 cursor-pointer items-center rounded-full border border-gray-300 px-4 text-sm font-semibold has-[:checked]:border-primary has-[:checked]:bg-primary has-[:checked]:text-white has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-primary dark:border-gray-600 uiv2:has-[:checked]:bg-v2-accent uiv2:has-[:checked]:text-v2-bg uiv3:has-[:checked]:bg-v3-accent uiv3:has-[:checked]:text-[#1a0b07] uiv4:border-2 uiv4:border-v4-ink uiv4:has-[:checked]:bg-v4-ink uiv4:has-[:checked]:text-v4-sheet"
          >
            <input
              type="radio"
              name={name}
              value={option}
              checked={value === option}
              onChange={() => onChange(option)}
              className="absolute inset-0 cursor-pointer opacity-0"
            />
            {text}
          </label>
        ))}
      </div>
    </fieldset>
  );
};
