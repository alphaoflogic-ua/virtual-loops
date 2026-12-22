// An incident runbook. A service is healthy when everything it needs is healthy and its own
// reading is within the limit, so `verify` opens itself, as deep as the dependencies go.
import { defineLoops } from '../src/index.ts';

type Service = { needs: string[]; reading: string; below: number };

const SERVICES: Record<string, Service> = {
  checkout: { needs: ['payments'], reading: 'error rate, in percent', below: 1 },
  payments: { needs: ['database'], reading: 'p95 latency, in milliseconds', below: 300 },
  database: { needs: [], reading: 'disk usage, in percent', below: 85 },
};

export const runbook = defineLoops({
  checks: {
    below: (value, limit) => {
      const reading = Number(value);
      if (value.trim() === '' || !Number.isFinite(reading)) return 'The value must be a plain number.';
      return reading < Number(limit) || `${reading} is not below ${limit}. Fix it and read it again.`;
    },
  },
  loops: {
    verify: {
      rules:
        'Help the on-call engineer get this one reading within its limit. ' +
        'Explain, suggest commands, discuss causes. Do not move on to other services.',
      steps: (input) => {
        const name = String(input);
        const service = SERVICES[name];
        if (!service) throw new Error(`Unknown service "${name}"`);
        return [
          ...service.needs.map((need) => ({
            id: need,
            goal: `${need} is healthy`,
            opens: 'verify',
            input: need,
          })),
          {
            id: 'reading',
            goal: `${name}: ${service.reading}, below ${service.below}`,
            check: { use: 'below', with: service.below },
          },
        ];
      },
      result: (_values, name) => `${name} is healthy`,
    },
  },
});
