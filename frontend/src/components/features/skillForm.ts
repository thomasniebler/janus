/** The fields of the skill editor and their checks. */

const SKILL_NAME_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

export type FormState = {
  name: string;
  description: string;
  license: string;
  content: string;
  /** The suggestion the draft came from; saving the skill closes it. */
  suggestion_id?: number;
};

export const EMPTY_FORM: FormState = {
  name: '',
  description: '',
  license: '',
  content: '',
};

export type FormErrors = Partial<Record<keyof FormState, string>>;

/** What keeps the form from being saved, by field. */
export const skillFormErrors = (form: FormState): FormErrors => {
  const errors: FormErrors = {};
  const name = form.name.trim();
  if (!name) {
    errors.name = 'Name is required';
  } else if (!SKILL_NAME_PATTERN.test(name)) {
    errors.name = 'Use lowercase letters, numbers, and hyphens only';
  }
  if (!form.content.trim()) {
    errors.content = 'Content is required';
  }
  return errors;
};
