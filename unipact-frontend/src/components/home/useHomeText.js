import { useOptions, withRules } from '../../utils/catalog';
import { HOME_TEXT } from './content';

// The home page's wording as admins last saved it, with today's project rules filled in
export const useHomeText = () => {
  const options = useOptions();
  return Object.fromEntries(Object.entries(HOME_TEXT).map(([key, original]) => {
    const value = options[key] ?? original;
    return [key, typeof value === 'string' ? withRules(value, options) : value.map(({ q, a }) => ({ q: withRules(q, options), a: withRules(a, options) }))];
  }));
};
