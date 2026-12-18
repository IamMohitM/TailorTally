import React, { useEffect, useState, useMemo } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import { fetchAPI } from '../api';
import { formatDate } from '../utils';
import { useNotification } from '../components/Notification';

import PrintableOrder from '../components/PrintableOrder';

export default function OrderDetails() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [order, setOrder] = useState(null);
  const [loading, setLoading] = useState(true);
  const [masterData, setMasterData] = useState({ products: [], schools: [] });
  
  // Order Meta Edit State
  const [isEditingMeta, setIsEditingMeta] = useState(false);
  const [showMetaEditConfirm, setShowMetaEditConfirm] = useState(false);
  const [metaEditPassword, setMetaEditPassword] = useState("");
  const [metaEditData, setMetaEditData] = useState({ slip_no: "", notes: "" });
  const [refreshing, setRefreshing] = useState(false);
  const [showDeleteOrderConfirm, setShowDeleteOrderConfirm] = useState(false);
  const [deleteOrderPassword, setDeleteOrderPassword] = useState("");
  const [deleting, setDeleting] = useState(false);
  const { showToast } = useNotification();

  useEffect(() => {
    loadOrder();
    loadMasterData();
  }, [id]);

  async function loadOrder() {
    // setLoading(true); // Don't block UI if just refreshing
    try {
      const data = await fetchAPI(`/orders/${id}`);
      setOrder(data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }

  async function loadMasterData() {
      try {
          const [products, schools] = await Promise.all([
             fetchAPI('/master-data/products').catch(() => []), 
             fetchAPI('/schools/').catch(() => [])
          ]);
          setMasterData({ products, schools });
      } catch (e) {
          console.error("Failed to load master data", e);
      }
  }

  const handlePrint = () => {
    window.print();
  };

  const [authorizedPasswordForMeta, setAuthorizedPasswordForMeta] = useState(null);

  async function handleVerifyMetaEditPassword() {
    if (!metaEditPassword) {
      showToast("Please enter the admin password", "error");
      return;
    }
    try {
      const isVerified = await fetchAPI('/admin/verify-password', {
        method: 'POST',
        body: JSON.stringify({ password: metaEditPassword })
      });
      if (isVerified) {
        setAuthorizedPasswordForMeta(metaEditPassword);
        setIsEditingMeta(true);
        setMetaEditData({ slip_no: order.slip_no || "", notes: order.notes || "" });
        setShowMetaEditConfirm(false);
        setMetaEditPassword("");
      } else {
        showToast("Invalid admin password", "error");
      }
    } catch (e) {
      showToast("Verification failed", "error");
    }
  }

  async function handleSaveMeta() {
    try {
      await fetchAPI(`/orders/${id}`, {
        method: 'PUT',
        body: JSON.stringify(metaEditData),
        headers: { 'X-Admin-Password': authorizedPasswordForMeta }
      });
      setIsEditingMeta(false);
      setAuthorizedPasswordForMeta(null);
      showToast("Order updated successfully", "success");
      loadOrder();
    } catch (e) {
      showToast("Failed to update order: " + e.message, "error");
    }
  }

  async function handleRefreshEstimates() {
    try {
      setRefreshing(true);
      const updatedOrder = await fetchAPI(`/orders/${id}/refresh`, {
        method: 'POST'
      });
      setOrder(updatedOrder);
      showToast("Estimates updated from master data successfully", "success");
    } catch (e) {
      console.error(e);
      showToast("Failed to refresh estimates: " + e.message, "error");
    } finally {
      setRefreshing(false);
    }
  }

  async function handleDeleteOrder() {
    if (!deleteOrderPassword) {
      showToast("Please enter the admin password", "error");
      return;
    }
    try {
      setDeleting(true);
      await fetchAPI(`/orders/${id}`, {
        method: 'DELETE',
        headers: { 'X-Admin-Password': deleteOrderPassword }
      });
      showToast("Order deleted successfully", "success");
      setShowDeleteOrderConfirm(false);
      setDeleteOrderPassword("");
      navigate('/');
    } catch (e) {
      showToast("Failed to delete order: " + e.message, "error");
    } finally {
      setDeleting(false);
    }
  }

  // Grouping Logic
  const processedLines = useMemo(() => {
      if (!order || !order.order_lines) return [];
      
      // 1. Sort lines to ensure groups are contiguous
      // Primary Sort: Product Name, Secondary: School Name
      const sortedLines = [...order.order_lines].sort((a, b) => {
          const pDiff = a.product_name.localeCompare(b.product_name);
          if (pDiff !== 0) return pDiff;
          const sA = a.school_name || "";
          const sB = b.school_name || "";
          const sDiff = sA.localeCompare(sB);
          if (sDiff !== 0) return sDiff;
          
          // Tie-breakers for stable sorting: Size, then ID
          if (a.size_id !== b.size_id) return a.size_id - b.size_id;
          return a.id - b.id;
      });

      // 2. Metadata for grouping
      const result = [];
      let currentGroupKey = null;
      let currentGroupStartIndex = 0;

      // Temporary holder for group stats
      let groupStatsMap = new Map(); 

      // First pass to determine groups and basic stats
      for (let i = 0; i < sortedLines.length; i++) {
          const line = sortedLines[i];
          // Key: Product + School + Unit + FabricWidth (to be safe if mixed units/widths usually shouldn't happen for same product but technically possible)
          const key = `${line.product_id}|${line.school_id}|${line.unit}`; // Ignored fabric width for loose visual grouping, can add if strictly needed
          
          if (key !== currentGroupKey) {
              // New Group
              if (currentGroupKey !== null) {
                  // Finalize previous group
                  const groupSize = i - currentGroupStartIndex;
                  result[currentGroupStartIndex].rowSpan = groupSize;
                  result[currentGroupStartIndex].groupStats = groupStatsMap.get(currentGroupKey);
              }
              
              currentGroupKey = key;
              currentGroupStartIndex = i;
              
              // Initialize stats for new group
              groupStatsMap.set(key, {
                  totalGiven: 0,
                  totalEst: 0,
                  totalUsed: 0,
                  hasGiven: false
              });
          }

          // Accumulate stats
          const stats = groupStatsMap.get(key);
          if (line.given_cloth != null) {
              stats.hasGiven = true;
              stats.totalGiven += parseFloat(line.given_cloth);
          }
           // Use total_material_req if available, else calc
          const est = line.total_material_req || (line.quantity * line.material_req_per_unit);
          stats.totalEst += est;
          stats.totalUsed += (line.delivered_qty || 0) * (line.material_req_per_unit || 0);
          
          // Add line to result with default props
          result.push({
              ...line,
              rowSpan: 0, // 0 means hidden, >0 means spans
              isGroupStart: false, // Will mark true for start
              groupStats: null // Will attach to start
          });
      }

      // Finalize last group
      if (currentGroupStartIndex < sortedLines.length) {
          const groupSize = sortedLines.length - currentGroupStartIndex;
          result[currentGroupStartIndex].rowSpan = groupSize;
          result[currentGroupStartIndex].groupStats = groupStatsMap.get(currentGroupKey);
      }
      
      if (result.length > 0) {
          // Mark group starts explicitly if rowSpan > 0 (already set above)
           // Actually, the loop set rowSpan on `result` objects at specific indices.
           // We just need to make sure `isGroupStart` is consistent or just check rowSpan.
      }

      return result;
  }, [order]);

  if (loading) return <div>Loading...</div>;
  if (!order) return <div>Order not found</div>;

  return (
    <div>
      <div className="no-print flex justify-between items-center" style={{marginBottom: '1rem'}}>
        <div>
            <h1>Order #{order.id}</h1>
            <div style={{ color: '#666', display: 'flex', gap: '1rem', alignItems: 'center' }}>
              <span>Tailor: {order.tailor_name}</span>
              <span>|</span>
              <span>Status: {order.status}</span>
              <span>|</span>
              <span>Slip No: <strong>{order.slip_no || '-'}</strong></span>
              {!isEditingMeta && (
                <button 
                  className="btn secondary" 
                  style={{ padding: '0.1rem 0.5rem', fontSize: '0.75rem' }}
                  onClick={() => setShowMetaEditConfirm(true)}
                >
                  Edit Slip/Notes
                </button>
              )}
            </div>
            {order.notes && (
              <div style={{ color: '#475569', fontSize: '0.9rem', marginTop: '0.35rem' }}>
                <strong>Notes:</strong> {order.notes}
              </div>
            )}
        </div>
        <div className="flex gap-2">
            <button 
                className="btn secondary" 
                onClick={handleRefreshEstimates} 
                disabled={refreshing}
            >
                {refreshing ? 'Refreshing...' : 'Refresh Estimates'}
            </button>
            <button className="btn" onClick={handlePrint}>Print / Save PDF</button>
            <button 
                className="btn danger" 
                onClick={() => setShowDeleteOrderConfirm(true)}
            >
                Delete Order
            </button>
        </div>
      </div>

      {isEditingMeta && (
        <div className="card no-print" style={{ background: '#fff7ed', border: '1px solid #fdba74', marginBottom: '1rem' }}>
          <div className="flex flex-wrap gap-4 items-end">
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label>Slip No.</label>
              <input 
                type="text" 
                className="input" 
                value={metaEditData.slip_no} 
                onChange={e => setMetaEditData({ ...metaEditData, slip_no: e.target.value })}
              />
            </div>
            <div className="form-group" style={{ marginBottom: 0, flex: 1 }}>
              <label>Notes</label>
              <input 
                type="text" 
                className="input" 
                value={metaEditData.notes} 
                onChange={e => setMetaEditData({ ...metaEditData, notes: e.target.value })}
              />
            </div>
            <div className="flex gap-2">
              <button className="btn success" onClick={handleSaveMeta}>Save</button>
              <button className="btn secondary" onClick={() => { setIsEditingMeta(false); setAuthorizedPasswordForMeta(null); }}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      {showMetaEditConfirm && (
        <div className="modal-overlay" style={{ zIndex: 300 }}>
          <div className="modal-content" style={{ maxWidth: '400px' }}>
            <h3 className="modal-title">Edit Order Details</h3>
            <p className="modal-message mb-4">Enter admin password to edit Slip No. or Notes.</p>
            <div className="form-group">
              <label>Admin Password</label>
              <input 
                type="password" 
                className="input" 
                value={metaEditPassword}
                onChange={e => setMetaEditPassword(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleVerifyMetaEditPassword()}
                autoFocus
              />
            </div>
            <div className="modal-actions mt-4">
              <button className="btn secondary" onClick={() => { setShowMetaEditConfirm(false); setMetaEditPassword(""); }}>Cancel</button>
              <button className="btn success" onClick={handleVerifyMetaEditPassword}>Verify</button>
            </div>
          </div>
        </div>
      )}

      {showDeleteOrderConfirm && (
        <div className="modal-overlay" style={{ zIndex: 300 }}>
          <div className="modal-content" style={{ maxWidth: '400px' }}>
            <h3 className="modal-title">Delete Order #{order.id}</h3>
            <p className="modal-message mb-4">
              Are you sure you want to delete this order? All items and history will be lost permanently.
            </p>
            <div className="form-group">
              <label>Admin Password</label>
              <input 
                type="password" 
                className="input" 
                value={deleteOrderPassword}
                onChange={e => setDeleteOrderPassword(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleDeleteOrder()}
                placeholder="Enter password"
                autoFocus
              />
            </div>
            <div className="modal-actions mt-4">
              <button 
                className="btn secondary" 
                onClick={() => { setShowDeleteOrderConfirm(false); setDeleteOrderPassword(""); }}
                disabled={deleting}
              >
                Cancel
              </button>
              <button 
                className="btn danger" 
                onClick={handleDeleteOrder}
                disabled={deleting}
              >
                {deleting ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="no-print card">
        <h3>Items</h3>

        <table style={{ border: 'none', boxShadow: 'none' }}>
            <thead>
                <tr>
                    <th>Product</th>
                    <th>School</th>
                    <th>Size</th>
                    <th>Material / Unit</th>
                    <th>Cloth (Given / In Hand)</th>
                    <th>Ordered</th>
                    <th>Delivered</th>
                    <th>Pending</th>
                    <th>Action</th>
                </tr>
            </thead>
            <tbody>
                {processedLines.map((line, index) => (
                   <OrderLineRow 
                       key={line.id} 
                       line={line} 
                       onUpdate={loadOrder} 
                       masterData={masterData}
                   />
                ))}
            </tbody>
        </table>
      </div>

      <PrintableOrder order={order} />
    </div>
  );
}



function OrderLineRow({ line, onUpdate, masterData }) {
    const { showToast } = useNotification();
    const isCompleted = line.pending_qty <= 0;
    const [deliveryQty, setDeliveryQty] = useState("");
    const [deliveryDate, setDeliveryDate] = useState(new Date().toISOString().split('T')[0]);
    const [recording, setRecording] = useState(false);
    const [showHistory, setShowHistory] = useState(false);
    const [showMenu, setShowMenu] = useState(false);
    const [showConfirmDelete, setShowConfirmDelete] = useState(false);
    const [deletePassword, setDeletePassword] = useState("");
    
    // Edit Mode State
    const [isEditing, setIsEditing] = useState(false);
    const [showEditConfirm, setShowEditConfirm] = useState(false);
    const [editPassword, setEditPassword] = useState("");
    const [authorizedPassword, setAuthorizedPassword] = useState(null); // Store verified password
    const [editData, setEditData] = useState({});

    // Material In Hand Calculation (Fallback if no stats)
    const materialInHand = (line.pending_qty * line.material_req_per_unit).toFixed(2);

    // Close menu on click outside
    useEffect(() => {
        const closeMenu = () => setShowMenu(false);
        if (showMenu) {
            document.addEventListener('click', closeMenu);
        }
        return () => document.removeEventListener('click', closeMenu);
    }, [showMenu]);

    function startEdit() {
        setEditData({
            product_id: line.product_id,
            school_id: line.school_id || null, // Ensure null if not set, not empty string
            size_id: line.size_id,
            quantity: line.quantity,
            fabric_width_inches: line.fabric_width_inches,
            given_cloth: line.given_cloth // ensure this is preserved/editable
        });
        // Prompt for password
        setShowEditConfirm(true);
    }
    
    async function handleVerifyEditPassword() {
        if (!editPassword) {
            showToast("Please enter the admin password", "error");
            return;
        }
        
        try {
            // Verify Password
            const isVerified = await fetchAPI('/admin/verify-password', {
                method: 'POST',
                body: JSON.stringify({ password: editPassword })
            });

            if (isVerified) {
                setAuthorizedPassword(editPassword); // Store for Save action
                setShowEditConfirm(false);
                setEditPassword("");
                setIsEditing(true);
            } else {
                 showToast("Invalid admin password", "error");
            }
        } catch (e) {
             showToast("Password verification failed: " + e.message, "error");
        }
    }

    async function handleSave() {
        if (!editData.quantity || editData.quantity <= 0) {
            showToast("Quantity must be greater than 0.", "error");
            return;
        }
        try {
            await fetchAPI(`/orders/lines/${line.id}`, {
                method: 'PUT',
                body: JSON.stringify(editData),
                headers: {
                    'X-Admin-Password': authorizedPassword
                }
            });
            setIsEditing(false);
            setAuthorizedPassword(null);
            showToast("Order item updated successfully.", "success");
            onUpdate();
        } catch (e) {
            console.error("Update failed", e);
            showToast("Could not update item: " + (e.message || "Unexpected error"), "error");
        }
    }

    async function handleDeleteConfirmed() {
        if (!deletePassword) {
            showToast("Please enter the admin password", "error");
            return;
        }

        try {
            await fetchAPI(`/orders/lines/${line.id}`, {
                method: 'DELETE',
                headers: {
                    'X-Admin-Password': deletePassword
                }
            });
            setShowConfirmDelete(false);
            setDeletePassword(""); // Reset
            showToast("Item deleted", "success");
            onUpdate();
        } catch (e) {
            showToast("Failed to delete line: " + e.message, "error");
        }
    }

    async function handleDeleteDelivery(deliveryId) {
        if (!window.confirm("Are you sure you want to delete this delivery log?")) {
            return;
        }

        try {
            await fetchAPI(`/orders/deliveries/${deliveryId}`, {
                method: 'DELETE',
                headers: {
                    'X-Admin-Password': authorizedPassword
                }
            });
            showToast("Delivery deleted", "success");
            onUpdate();
        } catch (e) {
            showToast("Failed to delete delivery: " + e.message, "error");
        }
    }

    async function handleDelivery() {
        const parsedQty = parseInt(deliveryQty, 10);
        if (!deliveryQty || isNaN(parsedQty) || parsedQty <= 0) {
            showToast("Please enter a delivery quantity greater than 0.", "error");
            return;
        }
        const parsedDate = deliveryDate ? new Date(deliveryDate) : null;
        const dateIso = parsedDate && !isNaN(parsedDate.getTime()) ? parsedDate.toISOString() : null;
        try {
            await fetchAPI(`/orders/lines/${line.id}/deliveries`, {
                method: 'POST',
                body: JSON.stringify({ 
                    quantity_delivered: parsedQty,
                    date_delivered: dateIso
                })
            });
            setRecording(false);
            setDeliveryQty("");
            showToast(`Recorded delivery of ${parsedQty} piece(s).`, "success");
            onUpdate();
        } catch (e) {
            showToast("Could not record delivery: " + e.message, "error");
        }
    }

    // --- RENDER LOGIC for GROUPING ---
    const isGroupStart = line.rowSpan > 0;
    const isHidden = line.rowSpan === 0;

    return (
        <>
            <tr>
                {/* Product Column - Merged */}
                {(!isHidden || isGroupStart) && isGroupStart && (
                     <td rowSpan={line.rowSpan} style={{ verticalAlign: 'top', background: '#fff' }}>
                         <strong>{line.product_name}</strong>
                     </td>
                )}
                
                {/* School Column - Merged */}
                {(!isHidden || isGroupStart) && isGroupStart && (
                    <td rowSpan={line.rowSpan} style={{ verticalAlign: 'top', background: '#fff' }}>
                        {line.school_name || '-'}
                    </td>
                )}

                {/* Size - Always per line */}
                <td>{line.size_label}</td>
                
                {/* Material / Unit - Always per line */}
                <td>{line.material_req_per_unit} {line.unit}</td>

                {/* Cloth (Given / Est / In Hand) - MERGED AGGREGATE */}
                {(!isHidden || isGroupStart) && isGroupStart && (
                    <td rowSpan={line.rowSpan} style={{ verticalAlign: 'top', background: '#fff', borderLeft: '1px solid #eee' }}>
                         {(() => {
                             const stats = line.groupStats;
                             if (!stats) return '-';

                             const { totalGiven, totalEst, totalUsed, hasGiven } = stats;
                             const inHand = totalGiven - totalUsed;
                             const unitLbl = (line.unit || 'meters').toLowerCase() === 'meters' ? 'm' : line.unit;
                             return (
                                <div style={{ fontSize: '0.88rem' }}>
                                    <div style={{ fontWeight: '600', color: '#333' }}>
                                        Given: {hasGiven ? `${totalGiven.toFixed(2)} ${unitLbl}` : '-'}
                                    </div>
                                    <div style={{ fontSize: '0.75rem', color: '#64748b' }}>
                                        Est: {totalEst.toFixed(2)} {unitLbl}
                                    </div>
                                    {hasGiven && (
                                      <div style={{ fontSize: '0.8rem', fontWeight: 'bold', color: inHand >= 0 ? '#2e7d32' : '#c62828' }}>
                                          In Hand: {inHand >= 0 ? '+' : ''}{inHand.toFixed(2)} {unitLbl}
                                      </div>
                                    )}
                                </div>
                             );
                         })()}
                    </td>
                )}

                {/* Ordered - Always per line */}
                <td>{line.quantity}</td>
                
                {/* Delivered - Always per line */}
                <td>{line.delivered_qty}</td>
                
                {/* Pending - Always per line */}
                <td style={{ color: isCompleted ? 'green' : 'orange', fontWeight: 'bold' }}>
                        {line.pending_qty}
                </td>

                <td className="relative">
                     {/* Edit Item Modal (rendered as modal so multi-size table rowSpan never breaks) */}
                     {isEditing && (
                        <div className="modal-overlay" style={{ zIndex: 120 }}>
                            <div className="modal-content" style={{ maxWidth: '520px', textAlign: 'left' }}>
                                <h3 className="modal-title" style={{ color: '#9a3412' }}>
                                    Edit Item: {line.product_name} ({line.size_label})
                                </h3>
                                <div className="flex flex-col gap-3 mt-3">
                                    <div className="form-group" style={{ marginBottom: 0 }}>
                                        <label style={{ fontSize: '0.85rem' }}>School</label>
                                        <select 
                                            className="input" 
                                            value={editData.school_id || ""} 
                                            onChange={e => {
                                                const val = e.target.value;
                                                setEditData({...editData, school_id: val === "" ? null : parseInt(val, 10)});
                                            }}
                                        >
                                            <option value="">No School / General</option>
                                            {masterData.schools.map(s => (
                                                <option key={s.id} value={s.id}>{s.name}</option>
                                            ))}
                                        </select>
                                    </div>
                                    <div className="flex gap-3">
                                        <div className="form-group flex-1" style={{ marginBottom: 0 }}>
                                            <label style={{ fontSize: '0.85rem' }}>Quantity</label>
                                            <input 
                                                type="number" min="1" className="input"
                                                value={editData.quantity ?? ""} 
                                                onChange={e => setEditData({...editData, quantity: e.target.value === "" ? "" : parseInt(e.target.value, 10)})} 
                                            />
                                        </div>
                                        <div className="form-group flex-1" style={{ marginBottom: 0 }}>
                                            <label style={{ fontSize: '0.85rem' }}>Given Cloth ({line.unit})</label>
                                            <input 
                                                type="number" step="0.01" className="input"
                                                value={editData.given_cloth ?? ""} 
                                                onChange={e => setEditData({...editData, given_cloth: e.target.value === "" ? null : parseFloat(e.target.value)})} 
                                            />
                                        </div>
                                    </div>
                                </div>

                                {line.deliveries && line.deliveries.length > 0 && (
                                    <div style={{ marginTop: '16px', borderTop: '1px solid #e2e8f0', paddingTop: '12px' }}>
                                        <strong style={{ fontSize: '0.9rem', color: '#9a3412', display: 'block', marginBottom: '8px' }}>
                                            Manage Deliveries
                                        </strong>
                                        <ul style={{ paddingLeft: 0, listStyle: 'none', maxHeight: '160px', overflowY: 'auto', margin: 0 }}>
                                            {line.deliveries.map(d => (
                                                <li key={d.id} style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '6px', background: '#fff7ed', padding: '6px 10px', borderRadius: '4px', border: '1px solid #fed7aa' }}>
                                                    <span>{formatDate(d.date_delivered)}</span>
                                                    <span><strong>{d.quantity_delivered}</strong> delivered</span>
                                                    <button 
                                                        className="btn danger" 
                                                        style={{ padding: '3px 8px', fontSize: '0.78rem', marginLeft: 'auto' }}
                                                        onClick={() => handleDeleteDelivery(d.id)}
                                                    >
                                                        Delete
                                                    </button>
                                                </li>
                                            ))}
                                        </ul>
                                    </div>
                                )}

                                <div className="modal-actions mt-4">
                                    <button
                                        className="btn secondary"
                                        onClick={() => { setIsEditing(false); setAuthorizedPassword(null); }}
                                    >
                                        Cancel
                                    </button>
                                    <button className="btn success" onClick={handleSave}>Save Changes</button>
                                </div>
                            </div>
                        </div>
                     )}

                     {/* Delivery History Modal (avoids breaking multi-size table rowSpan) */}
                     {showHistory && (
                        <div className="modal-overlay" style={{ zIndex: 110 }} onClick={() => setShowHistory(false)}>
                            <div className="modal-content" style={{ maxWidth: '420px', textAlign: 'left' }} onClick={e => e.stopPropagation()}>
                                <h3 className="modal-title">
                                    Delivery Log — {line.product_name} ({line.size_label})
                                </h3>
                                {line.deliveries && line.deliveries.length > 0 ? (
                                    <ul style={{ margin: '0.75rem 0', paddingLeft: '1.25rem', fontSize: '0.92rem' }}>
                                        {line.deliveries.map(d => (
                                            <li key={d.id} style={{ marginBottom: '0.4rem' }}>
                                                {formatDate(d.date_delivered)}: <strong>{d.quantity_delivered}</strong> delivered
                                            </li>
                                        ))}
                                    </ul>
                                ) : (
                                    <div style={{ fontStyle: 'italic', color: '#64748b', margin: '0.75rem 0' }}>
                                        No deliveries recorded yet.
                                    </div>
                                )}
                                <div className="modal-actions mt-4">
                                    <button className="btn secondary" onClick={() => setShowHistory(false)}>Close</button>
                                </div>
                            </div>
                        </div>
                     )}

                     {/* Edit Confirmation Modal */}
                     {showEditConfirm && (
                        <div className="modal-overlay" style={{ zIndex: 100 }}>
                            <div className="modal-content" style={{ maxWidth: '400px' }}>
                                <h3 className="modal-title">Unlock Item for Editing</h3>
                                <p className="modal-message mb-4">
                                    Please enter the admin password to edit <strong>{line.product_name}</strong>.
                                </p>
                                <div className="form-group">
                                    <label style={{ fontSize: '0.9rem' }}>Admin Password</label>
                                    <input 
                                        type="password" 
                                        className="input" 
                                        value={editPassword}
                                        onChange={e => setEditPassword(e.target.value)}
                                        onKeyDown={e => e.key === 'Enter' && handleVerifyEditPassword()}
                                        placeholder="Enter password"
                                        autoFocus
                                    />
                                </div>
                                <div className="modal-actions mt-4">
                                    <button className="btn secondary" onClick={() => { setShowEditConfirm(false); setEditPassword(""); }}>Cancel</button>
                                    <button className="btn success" onClick={handleVerifyEditPassword}>Unlock</button>
                                </div>
                            </div>
                        </div>
                    )}

                     {/* Confirmation Modal */}
                     {showConfirmDelete && (
                        <div className="modal-overlay" style={{ zIndex: 100 }}>
                            <div className="modal-content" style={{ maxWidth: '400px' }}>
                                <h3 className="modal-title">Delete Item</h3>
                                <p className="modal-message mb-4">
                                    Are you sure you want to delete <strong>{line.product_name}</strong>?
                                </p>
                                <div className="form-group">
                                    <label style={{ fontSize: '0.9rem' }}>Admin Password</label>
                                    <input 
                                        type="password" 
                                        className="input" 
                                        value={deletePassword}
                                        onChange={e => setDeletePassword(e.target.value)}
                                        placeholder="Enter password"
                                        autoFocus
                                    />
                                </div>
                                <div className="modal-actions mt-4">
                                    <button className="btn secondary" onClick={() => { setShowConfirmDelete(false); setDeletePassword(""); }}>Cancel</button>
                                    <button className="btn danger" onClick={handleDeleteConfirmed}>Delete</button>
                                </div>
                            </div>
                        </div>
                    )}

                    <div className="flex gap-2 items-center">
                        {isCompleted ? (
                             <span className="badge success">Done</span>
                        ) : (
                            recording ? (
                                 <div className="flex gap-2 items-center" style={{ position: 'absolute', right: 0, top: '50%', transform: 'translateY(-50%)', background: 'white', padding: '12px', borderRadius: '8px', border: '1px solid #ddd', boxShadow: '0 4px 12px rgba(0,0,0,0.15)', zIndex: 60, minWidth: '320px' }}>
                                    <div className="flex flex-col gap-1">
                                        <span style={{ fontSize: '0.7rem', fontWeight: 'bold', color: '#666' }}>Date</span>
                                        <input 
                                            type="date" 
                                            className="input" 
                                            style={{ padding: '0.4rem', fontSize: '0.85rem' }} 
                                            value={deliveryDate} 
                                            onChange={e => setDeliveryDate(e.target.value)}
                                            onKeyDown={e => e.key === 'Enter' && handleDelivery()}
                                        />
                                    </div>
                                    <div className="flex flex-col gap-1">
                                        <span style={{ fontSize: '0.7rem', fontWeight: 'bold', color: '#666' }}>Qty</span>
                                        <input 
                                            type="number" 
                                            className="input" 
                                            style={{ width: '70px', padding: '0.4rem', fontSize: '0.85rem' }} 
                                            value={deliveryQty} 
                                            onChange={e => setDeliveryQty(e.target.value)}
                                            onKeyDown={e => e.key === 'Enter' && handleDelivery()}
                                            placeholder="Qty"
                                            autoFocus
                                        />
                                    </div>
                                    <div className="flex gap-2 ml-2">
                                        <button className="btn success" style={{ padding: '0.5rem 0.8rem' }} onClick={handleDelivery} title="Save Delivery">Log</button>
                                        <button className="btn secondary" style={{ padding: '0.5rem 0.8rem' }} onClick={() => setRecording(false)} title="Cancel">Cancel</button>
                                    </div>
                                </div>
                            ) : (
                                <button 
                                    className="btn success" 
                                    style={{ padding: '0.2rem 0.5rem', fontSize: '0.8rem', display: 'flex', alignItems: 'center', gap: '4px' }} 
                                    onClick={() => setRecording(true)}
                                    title="Record Delivery"
                                >
                                    <span>+</span> Del
                                </button>
                            )
                        )}

                        {/* Meatball Menu */}
                        <div className="relative">
                            <button 
                                className="icon-btn" 
                                onClick={(e) => {
                                    e.stopPropagation(); // Prevent closing immediately
                                    setShowMenu(!showMenu);
                                }}
                            >
                                <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                    <circle cx="12" cy="12" r="1"></circle>
                                    <circle cx="12" cy="5" r="1"></circle>
                                    <circle cx="12" cy="19" r="1"></circle>
                                </svg>
                            </button>
                            
                            {showMenu && (
                                <div className="dropdown-menu">
                                    <button 
                                        className="dropdown-item" 
                                        onClick={() => { setShowHistory(!showHistory); }}
                                    >
                                        {showHistory ? 'Hide Log' : 'View Log'}
                                    </button>
                                    <button 
                                        className="dropdown-item" 
                                        onClick={() => startEdit()}
                                    >
                                        Edit Item
                                    </button>
                                    {!isCompleted && (
                                        <button 
                                            className="dropdown-item danger" 
                                            onClick={() => setShowConfirmDelete(true)}
                                        >
                                            Delete Item
                                        </button>
                                    )}
                                </div>
                            )}
                        </div>
                    </div>
                </td>
            </tr>
        </>
    )
}
