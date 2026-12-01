import React, { useState, useRef, useEffect } from 'react';

export default function MultiSelectDropdown({
  options = [],
  selectedValues = [],
  onChange,
  allLabel = 'All',
  placeholderSearch = 'Search...',
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const containerRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const handleEscape = (e) => {
      if (e.key === 'Escape') {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleEscape);
    };
  }, []);

  const selectedSet = new Set(selectedValues.map(String));

  const toggleValue = (val) => {
    const strVal = String(val);
    if (selectedSet.has(strVal)) {
      onChange(selectedValues.filter((v) => String(v) !== strVal));
    } else {
      onChange([...selectedValues, val]);
    }
  };

  const selectedLabels = options
    .filter((opt) => selectedSet.has(String(opt.value)))
    .map((opt) => opt.label);

  let displayText = allLabel;
  if (selectedLabels.length > 0 && selectedLabels.length <= 2) {
    displayText = selectedLabels.join(', ');
  } else if (selectedLabels.length > 2) {
    displayText = `${selectedLabels.length} selected`;
  }

  const normalizedQuery = query.trim().toLowerCase();
  const filteredOptions = normalizedQuery
    ? options.filter((opt) => opt.label.toLowerCase().includes(normalizedQuery))
    : options;

  const showSearch = options.length > 6;

  return (
    <div ref={containerRef} style={{ position: 'relative', width: '100%' }}>
      <button
        type="button"
        className="input"
        aria-haspopup="listbox"
        aria-expanded={open}
        title={selectedLabels.length > 0 ? selectedLabels.join(', ') : allLabel}
        onClick={() => setOpen((prev) => !prev)}
        style={{
          padding: '0.35rem 0.5rem',
          fontSize: '0.85rem',
          background: '#ffffff',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '0.4rem',
          cursor: 'pointer',
          textAlign: 'left',
          color: selectedLabels.length > 0 ? '#0f172a' : '#475569',
          fontWeight: selectedLabels.length > 0 ? '600' : '400',
          borderColor: selectedLabels.length > 0 ? '#3b82f6' : undefined,
        }}
      >
        <span
          style={{
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
            flex: 1,
          }}
        >
          {displayText}
        </span>
        <span style={{ fontSize: '0.65rem', color: '#64748b', flexShrink: 0 }}>
          {open ? '▲' : '▼'}
        </span>
      </button>

      {open && (
        <div
          style={{
            position: 'absolute',
            top: 'calc(100% + 4px)',
            left: 0,
            minWidth: '100%',
            width: 'max-content',
            maxWidth: '280px',
            background: '#ffffff',
            border: '1px solid #cbd5e1',
            borderRadius: '0.375rem',
            boxShadow: '0 10px 15px -3px rgba(0, 0, 0, 0.12)',
            zIndex: 50,
            padding: '0.4rem',
          }}
        >
          {showSearch && (
            <input
              type="text"
              className="input"
              placeholder={placeholderSearch}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              style={{
                padding: '0.3rem 0.45rem',
                fontSize: '0.8rem',
                marginBottom: '0.35rem',
              }}
            />
          )}

          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              padding: '0.15rem 0.25rem 0.3rem',
              borderBottom: '1px solid #f1f5f9',
              marginBottom: '0.25rem',
              fontSize: '0.75rem',
            }}
          >
            <button
              type="button"
              onClick={() => onChange(options.map((o) => o.value))}
              style={{
                background: 'none',
                border: 'none',
                color: '#2563eb',
                cursor: 'pointer',
                padding: 0,
                fontWeight: '600',
              }}
            >
              Select all
            </button>
            <button
              type="button"
              onClick={() => onChange([])}
              style={{
                background: 'none',
                border: 'none',
                color: selectedValues.length > 0 ? '#dc2626' : '#94a3b8',
                cursor: selectedValues.length > 0 ? 'pointer' : 'default',
                padding: 0,
                fontWeight: '600',
              }}
              disabled={selectedValues.length === 0}
            >
              Clear
            </button>
          </div>

          <div style={{ maxHeight: '220px', overflowY: 'auto' }}>
            {filteredOptions.length === 0 ? (
              <div style={{ padding: '0.4rem', fontSize: '0.8rem', color: '#94a3b8', textAlign: 'center' }}>
                No matches
              </div>
            ) : (
              filteredOptions.map((opt) => {
                const checked = selectedSet.has(String(opt.value));
                return (
                  <label
                    key={opt.value}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.45rem',
                      padding: '0.3rem 0.4rem',
                      borderRadius: '0.25rem',
                      cursor: 'pointer',
                      fontSize: '0.82rem',
                      fontWeight: checked ? '600' : '400',
                      color: '#1e293b',
                      background: checked ? '#eff6ff' : 'transparent',
                      marginBottom: '1px',
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleValue(opt.value)}
                      style={{ cursor: 'pointer', margin: 0 }}
                    />
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {opt.label}
                    </span>
                  </label>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
