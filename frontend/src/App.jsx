import React from 'react';
import Dashboard from './pages/Dashboard';

/**
 * Main Entry Point
 * Renders the Dashboard directly to avoid react-router-dom dependencies.
 */
function App() {
  return (
    <div className="min-h-screen bg-gray-50">
      <Dashboard />
    </div>
  );
}

export default App;