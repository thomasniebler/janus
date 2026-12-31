import React from 'react';
import { Link } from 'react-router-dom';

import { topicPath } from './topicLinks';

/** Names the topic another one is filed under, and leads there. */
export const ParentTopic: React.FC<{ topic: { id: number; title: string } }> = ({ topic }) => (
  <p className="text-xs text-gray-500 dark:text-gray-400">
    Filed under{' '}
    <Link to={topicPath(topic.id)} className="text-primary underline-offset-2 hover:underline">
      {topic.title}
    </Link>
  </p>
);
