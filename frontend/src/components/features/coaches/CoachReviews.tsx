import React from 'react';
import type { Coach, CoachReview } from '../../../lib/coachesApi';
import { formatServerDate } from '../../../lib/serverTime';
import { Button } from '../../ui/Button';
import type { CoachActions } from './coachQuestions';
import { LIGHTS, amount, cutText, reasonText } from './coachText';

const Light: React.FC<{ review: CoachReview }> = ({ review }) => (
  <span className="inline-flex items-center gap-2 font-semibold">
    <span aria-hidden className={`inline-block size-3.5 shrink-0 rounded-full ${LIGHTS[review.light].dot}`} />
    {LIGHTS[review.light].label}
  </span>
);

const weekOf = (review: CoachReview) => `Week of ${formatServerDate(review.week_start, { month: 'short', day: 'numeric' })}`;

const sums = (review: CoachReview, unit: string) =>
  `${amount(review.actual)} of ${amount(review.planned)} ${unit}, ${review.units_done} of ${review.units_planned} units`;

/** The verdict on the last week with its reason and consequence; the earlier ones fold away below it. */
export const CoachReviews: React.FC<{ coach: Coach; actions: CoachActions }> = ({ coach, actions }) => {
  const [latest, ...earlier] = coach.reviews;
  if (!latest) return null;
  return (
    <section aria-label="Weekly verdict" className="space-y-2">
      <h3 className="font-bold">{weekOf(latest)}</h3>
      <p><Light review={latest} /></p>
      <p className="text-sm">
        {sums(latest, coach.unit)}. {[reasonText(latest), cutText(latest)].filter(Boolean).join(' ')}
      </p>
      {latest.cut_status === 'suggested' && (
        <Button
          isLoading={actions.running?.kind === 'apply'}
          disabled={Boolean(actions.running)}
          onClick={() => actions.run({ kind: 'apply', reviewId: latest.id })}
        >
          Shorten next week
        </Button>
      )}
      {earlier.length > 0 && (
        <details className="text-sm">
          <summary className="min-h-11 cursor-pointer content-center font-semibold">Earlier weeks</summary>
          <ul className="space-y-2">
            {earlier.map((review) => (
              <li key={review.id}>
                {weekOf(review)}: <Light review={review} />
                <span className="block text-gray-500 dark:text-gray-400">{sums(review, coach.unit)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
};
