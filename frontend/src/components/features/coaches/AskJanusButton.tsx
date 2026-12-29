import React, { useState } from 'react';
import { MessageCircle } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useChatSession } from '../../../contexts/chatSession';
import { Button } from '../../ui/Button';

interface AskJanusButtonProps {
  /** What the coach is for and its goal, as far as the owner typed them. */
  topic: string;
}

/** Hands the setup over to the chat, where Janus asks for the rest and looks for the plan. */
export const AskJanusButton: React.FC<AskJanusButtonProps> = ({ topic }) => {
  const navigate = useNavigate();
  const { sendText } = useChatSession();
  const [isRefused, setIsRefused] = useState(false);

  const ask = () => {
    if (sendText(topic ? `Start a coach for me: ${topic}` : 'Start a coach for me.')) navigate('/chat');
    else setIsRefused(true);
  };

  return (
    <div className="space-y-2">
      <Button type="button" size="lg" icon={<MessageCircle size={18} aria-hidden />} onClick={ask}>
        Set it up with Janus
      </Button>
      <p className="text-sm">Janus asks for the rest in chat and looks for your plan.</p>
      {isRefused && (
        <p role="alert" className="text-sm font-medium text-red-600 dark:text-red-400">
          Too many messages are waiting in the chat. Try again in a moment.
        </p>
      )}
    </div>
  );
};
