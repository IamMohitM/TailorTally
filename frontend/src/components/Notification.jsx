import React, { useState, useRef, createContext, useContext } from 'react';

const NotificationContext = createContext();

export function NotificationProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const [modal, setModal] = useState(null);
  const nextToastId = useRef(0);

  const showToast = (message, type = 'info') => {
    nextToastId.current += 1;
    const id = `${Date.now()}-${nextToastId.current}`;
    setToasts(prev => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts(prev => prev.filter(t => t.id !== id));
    }, 5000);
  };

  const showConfirm = (title, message, onConfirm) => {
    setModal({ title, message, onConfirm });
  };

  const closeToast = (id) => {
    setToasts(prev => prev.filter(t => t.id !== id));
  };

  return (
    <NotificationContext.Provider value={{ showToast, showConfirm }}>
      {children}
      
      {/* Toast Container */}
      <div className="toast-container">
        {toasts.map(toast => (
          <div key={toast.id} className={`toast ${toast.type}`}>
            <span className="toast-message">{toast.message}</span>
            <button className="toast-close" onClick={() => closeToast(toast.id)}>✕</button>
          </div>
        ))}
      </div>

      {/* Confirmation Modal */}
      {modal && (
        <div className="modal-overlay">
          <div className="modal-content">
            <h3 className="modal-title">{modal.title}</h3>
            <p className="modal-message">{modal.message}</p>
            <div className="modal-actions">
              <button 
                className="btn secondary" 
                onClick={() => setModal(null)}
              >
                Cancel
              </button>
              <button 
                className="btn danger" 
                onClick={() => {
                  modal.onConfirm();
                  setModal(null);
                }}
              >
                Confirm
              </button>
            </div>
          </div>
        </div>
      )}
    </NotificationContext.Provider>
  );
}

export const useNotification = () => useContext(NotificationContext);
