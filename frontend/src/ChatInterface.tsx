import React, { useState, useRef, useEffect } from 'react';
import GraphVisualizer from './GraphVisualizer';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
}

interface Repository {
  id: string;
  name: string;
  description: string;
  indexed: boolean;
  last_updated: string;
}

const ChatInterface: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [selectedRepo, setSelectedRepo] = useState<string>('');
  const [activeTab, setActiveTab] = useState<'chat' | 'graph'>('chat');
  const [graphData, setGraphData] = useState<any>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    // Load available repositories
    fetchRepositories();
  }, []);

  const fetchRepositories = async () => {
    try {
      const response = await fetch('/api/v1/query/repositories');
      const data = await response.json();
      setRepositories(data.repositories || []);
      if (data.repositories && data.repositories.length > 0) {
        setSelectedRepo(data.repositories[0].id);
      }
    } catch (error) {
      console.error('Failed to load repositories:', error);
    }
  };

  const sendMessage = async () => {
    if (!input.trim() || !selectedRepo) return;

    const userMessage: Message = {
      role: 'user',
      content: input,
      timestamp: new Date()
    };

    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setIsLoading(true);

    try {
      const response = await fetch('/api/v1/query/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          messages: [...messages, userMessage].map(msg => ({
            role: msg.role,
            content: msg.content
          })),
          repo_id: selectedRepo
        })
      });

      const data = await response.json();

      const assistantMessage: Message = {
        role: 'assistant',
        content: data.answer || data.error || 'Sorry, I encountered an error.',
        timestamp: new Date()
      };

      setMessages(prev => [...prev, assistantMessage]);
    } catch (error) {
      console.error('Failed to send message:', error);
      const errorMessage: Message = {
        role: 'assistant',
        content: 'Sorry, I encountered an error while processing your request.',
        timestamp: new Date()
      };
      setMessages(prev => [...prev, errorMessage]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const fetchGraphData = async () => {
    if (!selectedRepo) return;
    try {
      const response = await fetch(`/api/v1/repositories/${selectedRepo}/graph`);
      const data = await response.json();
      setGraphData(data);
    } catch (error) {
      console.error('Failed to load graph data:', error);
    }
  };

  useEffect(() => {
    if (activeTab === 'graph' && selectedRepo) {
      fetchGraphData();
    }
  }, [activeTab, selectedRepo]);

  const handleNodeClick = (nodeId: string) => {
    // Handle node click - could navigate to code or show details
    console.log('Node clicked:', nodeId);
  };

  return (
    <div className="chat-container">
      <div className="chat-header">
        <h2>AI Code Intelligence</h2>
        <div className="header-controls">
          <div className="tabs">
            <button
              className={`tab-button ${activeTab === 'chat' ? 'active' : ''}`}
              onClick={() => setActiveTab('chat')}
            >
              Chat
            </button>
            <button
              className={`tab-button ${activeTab === 'graph' ? 'active' : ''}`}
              onClick={() => setActiveTab('graph')}
            >
              Knowledge Graph
            </button>
          </div>
          <div className="repo-selector">
            <select
              value={selectedRepo}
              onChange={(e) => setSelectedRepo(e.target.value)}
              className="repo-select"
            >
              <option value="">Select Repository</option>
              {repositories.map(repo => (
                <option key={repo.id} value={repo.id}>
                  {repo.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {activeTab === 'chat' ? (
        <>
          <div className="messages-container">
        {messages.length === 0 && (
          <div className="welcome-message">
            <h3>Welcome to AI Code Intelligence!</h3>
            <p>Select a repository and ask me questions about the codebase. I can help you understand functions, explain code, find similar implementations, and answer questions about your repository.</p>
            <div className="example-questions">
              <p><strong>Example questions:</strong></p>
              <ul>
                <li>"What does the main function do?"</li>
                <li>"Find all database connection functions"</li>
                <li>"Explain how authentication works"</li>
                <li>"Show me examples of error handling"</li>
              </ul>
            </div>
          </div>
        )}

        {messages.map((message, index) => (
          <div key={index} className={`message ${message.role}`}>
            <div className="message-header">
              <span className="role">{message.role === 'user' ? 'You' : 'Assistant'}</span>
              <span className="timestamp">
                {message.timestamp.toLocaleTimeString()}
              </span>
            </div>
            <div className="message-content">
              {message.content.split('\n').map((line, i) => (
                <div key={i}>{line}</div>
              ))}
            </div>
          </div>
        ))}

        {isLoading && (
          <div className="message assistant loading">
            <div className="message-content">
              <div className="typing-indicator">
                <span></span>
                <span></span>
                <span></span>
              </div>
              Thinking...
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
          </div>

          <div className="input-container">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyPress={handleKeyPress}
              placeholder={selectedRepo ? "Ask about the codebase..." : "Select a repository first"}
              disabled={!selectedRepo || isLoading}
              rows={3}
              className="message-input"
            />
            <button
              onClick={sendMessage}
              disabled={!input.trim() || !selectedRepo || isLoading}
              className="send-button"
            >
              {isLoading ? '...' : 'Send'}
            </button>
          </div>
        </>
      ) : (
        <div className="graph-container">
          {graphData ? (
            <GraphVisualizer graphData={graphData} repoId={selectedRepo} onNodeClick={handleNodeClick} />
          ) : (
            <div className="graph-placeholder">
              <p>Loading knowledge graph...</p>
            </div>
          )}
        </div>
      )}

      <style jsx>{`
        .chat-container {
          display: flex;
          flex-direction: column;
          height: 100vh;
          max-width: 800px;
          margin: 0 auto;
          background: #f5f5f5;
          border-radius: 8px;
          overflow: hidden;
          box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }

        .chat-header {
          background: #2563eb;
          color: white;
          padding: 1rem;
          display: flex;
          justify-content: space-between;
          align-items: center;
        }

        .chat-header h2 {
          margin: 0;
          font-size: 1.2rem;
        }

        .header-controls {
          display: flex;
          align-items: center;
          gap: 1rem;
        }

        .tabs {
          display: flex;
          gap: 0.5rem;
        }

        .tab-button {
          background: transparent;
          border: 1px solid rgba(255, 255, 255, 0.3);
          color: white;
          padding: 0.5rem 1rem;
          border-radius: 4px;
          cursor: pointer;
          font-size: 0.9rem;
          transition: all 0.2s;
        }

        .tab-button:hover {
          background: rgba(255, 255, 255, 0.1);
        }

        .tab-button.active {
          background: rgba(255, 255, 255, 0.2);
          border-color: white;
        }

        .repo-selector {
          display: flex;
          align-items: center;
        }

        .graph-container {
          flex: 1;
          background: white;
        }

        .graph-placeholder {
          display: flex;
          justify-content: center;
          align-items: center;
          height: 400px;
          color: #666;
        }

        .repo-select {
          padding: 0.5rem;
          border-radius: 4px;
          border: none;
          background: white;
          color: #333;
          font-size: 0.9rem;
        }

        .messages-container {
          flex: 1;
          overflow-y: auto;
          padding: 1rem;
          background: white;
        }

        .welcome-message {
          text-align: center;
          color: #666;
          margin-top: 2rem;
        }

        .welcome-message h3 {
          color: #333;
          margin-bottom: 1rem;
        }

        .example-questions {
          margin-top: 1rem;
          text-align: left;
          display: inline-block;
        }

        .example-questions ul {
          margin: 0.5rem 0;
          padding-left: 1.5rem;
        }

        .example-questions li {
          margin: 0.25rem 0;
          font-size: 0.9rem;
        }

        .message {
          margin-bottom: 1rem;
          padding: 0.75rem;
          border-radius: 8px;
          max-width: 80%;
        }

        .message.user {
          background: #2563eb;
          color: white;
          margin-left: auto;
          text-align: right;
        }

        .message.assistant {
          background: #f0f0f0;
          color: #333;
          margin-right: auto;
        }

        .message.loading {
          opacity: 0.7;
        }

        .message-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          margin-bottom: 0.5rem;
          font-size: 0.8rem;
          opacity: 0.7;
        }

        .role {
          font-weight: bold;
        }

        .timestamp {
          font-size: 0.7rem;
        }

        .typing-indicator {
          display: inline-block;
          margin-right: 0.5rem;
        }

        .typing-indicator span {
          display: inline-block;
          width: 4px;
          height: 4px;
          border-radius: 50%;
          background: #666;
          animation: typing 1.4s infinite;
          margin: 0 1px;
        }

        .typing-indicator span:nth-child(2) {
          animation-delay: 0.2s;
        }

        .typing-indicator span:nth-child(3) {
          animation-delay: 0.4s;
        }

        @keyframes typing {
          0%, 60%, 100% {
            opacity: 0.3;
            transform: translateY(0);
          }
          30% {
            opacity: 1;
            transform: translateY(-5px);
          }
        }

        .input-container {
          display: flex;
          padding: 1rem;
          background: #f9f9f9;
          border-top: 1px solid #e0e0e0;
        }

        .message-input {
          flex: 1;
          padding: 0.75rem;
          border: 1px solid #ddd;
          border-radius: 4px;
          resize: none;
          font-family: inherit;
          font-size: 1rem;
          margin-right: 0.5rem;
        }

        .message-input:disabled {
          background: #f5f5f5;
          cursor: not-allowed;
        }

        .send-button {
          padding: 0.75rem 1.5rem;
          background: #2563eb;
          color: white;
          border: none;
          border-radius: 4px;
          cursor: pointer;
          font-size: 1rem;
          transition: background 0.2s;
        }

        .send-button:hover:not(:disabled) {
          background: #1d4ed8;
        }

        .send-button:disabled {
          background: #ccc;
          cursor: not-allowed;
        }

        @media (max-width: 600px) {
          .chat-container {
            height: 100vh;
            border-radius: 0;
          }

          .chat-header {
            flex-direction: column;
            gap: 0.5rem;
            align-items: flex-start;
          }

          .repo-select {
            width: 100%;
          }

          .message {
            max-width: 90%;
          }
        }
      `}</style>
    </div>
  );
};

export default ChatInterface;
