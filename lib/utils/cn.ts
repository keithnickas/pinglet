import classname, { ClassValue } from 'clsx';

export function cn(...classes: ClassValue[]) {
  return classname(...classes);
}
