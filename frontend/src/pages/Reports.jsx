import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { API_BASE_URL, fetchAPI } from '../api';
import { useNotification } from '../components/Notification';
import MultiSelectDropdown from '../components/MultiSelectDropdown';

const STATUS_OPTIONS = [
  { value: 'Pending', label: 'Pending' },
  { value: 'In Progress', label: 'In Progress' },
  { value: 'Completed', label: 'Completed' },
];

const sortByNameAlpha = (items = []) =>
  [...items].sort((a, b) =>
    (a?.name || '').trim().localeCompare((b?.name || '').trim(), undefined, {
      sensitivity: 'base',
      numeric: true,
    })
  );

export default function Reports() {
  const { showToast } = useNotification();

  // Filters State
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [selectedSchoolIds, setSelectedSchoolIds] = useState([]);
  const [selectedTailorIds, setSelectedTailorIds] = useState([]);
  const [selectedProductIds, setSelectedProductIds] = useState([]);
  const [selectedStatuses, setSelectedStatuses] = useState([]);

  // Dropdown options
  const [schools, setSchools] = useState([]);
  const [tailors, setTailors] = useState([]);
  const [products, setProducts] = useState([]);

  // Report Data
  const [reportData, setReportData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [expandedTailors, setExpandedTailors] = useState({});

  // Load Schools, Tailors, and Products for dropdowns (sorted alphabetically)
  useEffect(() => {
    async function loadOptions() {
      try {
        const [schoolsData, tailorsData, productsData] = await Promise.all([
          fetchAPI('/schools/'),
          fetchAPI('/master-data/tailors'),
          fetchAPI('/master-data/products')
        ]);
        setSchools(sortByNameAlpha(schoolsData || []));
        setTailors(sortByNameAlpha(tailorsData || []));
        setProducts(sortByNameAlpha(productsData || []));
      } catch (err) {
        console.error("Failed to load filter options:", err);
      }
    }
    loadOptions();
  }, []);

  const buildFilterQueryString = () => {
    const params = new URLSearchParams();
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);
    selectedSchoolIds.forEach((id) => params.append('school_id', id));
    selectedTailorIds.forEach((id) => params.append('tailor_id', id));
    selectedProductIds.forEach((id) => params.append('product_id', id));
    selectedStatuses.forEach((st) => params.append('status', st));
    const qs = params.toString();
    return qs ? `?${qs}` : '';
  };

  // Fetch Report Data
  const fetchReport = async () => {
    setLoading(true);
    try {
      const endpoint = `/reports/cloth-tally${buildFilterQueryString()}`;
      const data = await fetchAPI(endpoint);
      setReportData(data);
    } catch (err) {
      console.error("Failed to fetch report:", err);
      showToast("Failed to load report data: " + err.message, "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchReport();
  }, [startDate, endDate, selectedSchoolIds, selectedTailorIds, selectedProductIds, selectedStatuses]);

  const handleClearFilters = () => {
    setStartDate('');
    setEndDate('');
    setSelectedSchoolIds([]);
    setSelectedTailorIds([]);
    setSelectedProductIds([]);
    setSelectedStatuses([]);
  };

  const toggleTailorOrders = (tailorId) => {
    setExpandedTailors((prev) => ({
      ...prev,
      [tailorId]: !prev[tailorId]
    }));
  };

  const [downloading, setDownloading] = useState(false);

  // Backend PDF Download using Blob
  const handleDownloadPDF = async () => {
    if (downloading) return;
    setDownloading(true);
    showToast("Generating PDF report...", "info");

    try {
      const downloadUrl = `${API_BASE_URL}/reports/cloth-tally/pdf${buildFilterQueryString()}`;

      const res = await fetch(downloadUrl);
      if (!res.ok) {
        throw new Error(`Server returned HTTP ${res.status}: ${res.statusText}`);
      }

      const blob = await res.blob();
      if (!blob || blob.size === 0) {
        throw new Error("Received empty PDF file from server");
      }

      // Try to get filename from header
      let filename = '';
      const disposition = res.headers.get('content-disposition');
      if (disposition && disposition.includes('filename=')) {
        const matches = disposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/);
        if (matches && matches[1]) {
          filename = matches[1].replace(/['"]/g, '').trim();
        }
      }
      if (!filename) {
        let schoolPart = 'all_schools';
        if (selectedSchoolIds.length === 1) {
          const schoolObj = schools.find((s) => String(s.id) === String(selectedSchoolIds[0]));
          schoolPart = schoolObj ? schoolObj.name.toLowerCase().replace(/[^a-z0-9]/g, '_') : 'school';
        } else if (selectedSchoolIds.length > 1) {
          schoolPart = `${selectedSchoolIds.length}_schools`;
        }
        let productPart = '';
        if (selectedProductIds.length === 1) {
          const prodObj = products.find((p) => String(p.id) === String(selectedProductIds[0]));
          productPart = prodObj ? `_${prodObj.name.toLowerCase().replace(/[^a-z0-9]/g, '_')}` : '_product';
        } else if (selectedProductIds.length > 1) {
          productPart = `_${selectedProductIds.length}_products`;
        }
        const statusPart = selectedStatuses.length > 0
          ? `_${selectedStatuses.map((s) => s.toLowerCase().replace(/[^a-z0-9]/g, '_')).join('_')}`
          : '';
        const datePart = (startDate || 'earliest') + '_to_' + (endDate || 'latest');
        filename = `cloth_tally_report_${schoolPart}${productPart}${statusPart}_${datePart}.pdf`;
      }

      const blobUrl = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.style.display = 'none';
      a.href = blobUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();

      setTimeout(() => {
        if (document.body.contains(a)) {
          document.body.removeChild(a);
        }
        window.URL.revokeObjectURL(blobUrl);
      }, 1500);

      showToast("PDF report downloaded successfully!", "success");
    } catch (err) {
      console.error("PDF download failed:", err);
      showToast("Download failed: " + (err.message || "Unknown error"), "error");
    } finally {
      setDownloading(false);
    }
  };

  const handlePrint = () => {
    window.print();
  };

  const overall = reportData?.overall_summary || {};
  const tailorsList = reportData?.tailor_summaries || [];
  const schoolsList = reportData?.school_details || [];
  const allProductGroups = reportData?.all_product_groups || [];
  const activeFilters = reportData?.filters || {};

  const formatUnit = (unit) => {
    const u = (unit || 'meters').trim().toLowerCase();
    return u === 'meters' ? 'm' : u;
  };

  const formatSignedMeters = (val, unit = 'meters') => {
    const num = Number(val || 0);
    return `${num >= 0 ? '+' : ''}${num.toFixed(2)} ${formatUnit(unit)}`;
  };

  return (
    <div className="reports-page" style={{ maxWidth: '1280px', margin: '0 auto', paddingBottom: '2rem' }}>
      {/* Top Header & Actions */}
      <div className="no-print flex justify-between items-center flex-wrap gap-3 mb-4" style={{ borderBottom: '1px solid #e2e8f0', paddingBottom: '0.75rem' }}>
        <div>
          <h1 style={{ margin: 0, fontSize: '1.5rem', color: '#1e293b' }}>Cloth Tally Report</h1>
          <p style={{ margin: '2px 0 0 0', color: '#64748b', fontSize: '0.85rem' }}>
            Tally fabric given to tailors against ordered requirements, delivered usage, and cloth still in hand
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            className="btn secondary"
            onClick={handlePrint}
            disabled={loading}
            style={{ padding: '0.45rem 0.9rem', fontSize: '0.85rem', cursor: loading ? 'not-allowed' : 'pointer' }}
          >
            🖨️ Print
          </button>
          <button
            className="btn"
            style={{ 
              background: downloading ? '#94a3b8' : '#2563eb', 
              color: '#fff', 
              padding: '0.45rem 1rem', 
              fontSize: '0.85rem', 
              fontWeight: '600',
              cursor: downloading ? 'not-allowed' : 'pointer'
            }}
            onClick={handleDownloadPDF}
            disabled={downloading}
          >
            {downloading ? '⏳ Generating PDF...' : '📥 Download PDF'}
          </button>
        </div>
      </div>

      {/* Simple, Compact Filter Bar */}
      <div className="card no-print mb-4" style={{ padding: '0.75rem 1rem', background: '#f8fafc', border: '1px solid #e2e8f0' }}>
        <div className="flex items-center flex-wrap gap-3 text-sm">
          <div className="flex items-center gap-2">
            <span style={{ fontWeight: '600', color: '#475569' }}>From:</span>
            <input
              type="date"
              className="input"
              style={{ padding: '0.35rem 0.5rem', fontSize: '0.85rem', width: '135px' }}
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
          </div>

          <div className="flex items-center gap-2">
            <span style={{ fontWeight: '600', color: '#475569' }}>To:</span>
            <input
              type="date"
              className="input"
              style={{ padding: '0.35rem 0.5rem', fontSize: '0.85rem', width: '135px' }}
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
          </div>

          <div className="flex items-center gap-2" style={{ minWidth: '180px', flex: '1 1 180px' }}>
            <span style={{ fontWeight: '600', color: '#475569' }}>School:</span>
            <MultiSelectDropdown
              options={schools.map((s) => ({ value: s.id, label: s.name }))}
              selectedValues={selectedSchoolIds}
              onChange={setSelectedSchoolIds}
              allLabel="All Schools"
              placeholderSearch="Search schools..."
            />
          </div>

          <div className="flex items-center gap-2" style={{ minWidth: '170px', flex: '1 1 170px' }}>
            <span style={{ fontWeight: '600', color: '#475569' }}>Tailor:</span>
            <MultiSelectDropdown
              options={tailors.map((t) => ({ value: t.id, label: t.name }))}
              selectedValues={selectedTailorIds}
              onChange={setSelectedTailorIds}
              allLabel="All Tailors"
              placeholderSearch="Search tailors..."
            />
          </div>

          <div className="flex items-center gap-2" style={{ minWidth: '170px', flex: '1 1 170px' }}>
            <span style={{ fontWeight: '600', color: '#475569' }}>Product:</span>
            <MultiSelectDropdown
              options={products.map((p) => ({ value: p.id, label: p.name }))}
              selectedValues={selectedProductIds}
              onChange={setSelectedProductIds}
              allLabel="All Products"
              placeholderSearch="Search products..."
            />
          </div>

          <div className="flex items-center gap-2" style={{ minWidth: '170px', flex: '1 1 170px' }}>
            <span style={{ fontWeight: '600', color: '#475569' }}>Status:</span>
            <MultiSelectDropdown
              options={STATUS_OPTIONS}
              selectedValues={selectedStatuses}
              onChange={setSelectedStatuses}
              allLabel="All Statuses"
            />
          </div>

          {(startDate || endDate || selectedSchoolIds.length > 0 || selectedTailorIds.length > 0 || selectedProductIds.length > 0 || selectedStatuses.length > 0) && (
            <button
              className="btn secondary"
              onClick={handleClearFilters}
              style={{ padding: '0.35rem 0.75rem', fontSize: '0.8rem', color: '#dc2626' }}
            >
              ✕ Clear
            </button>
          )}
        </div>
      </div>

      {loading && !reportData ? (
        <div style={{ padding: '3rem', textAlign: 'center', color: '#64748b' }}>
          Loading report data...
        </div>
      ) : (
        <div id="report-printable-area">
          {/* Print-only Compact Document Title */}
          <div className="print-only report-print-header">
            <h2 style={{ margin: 0, fontSize: '12pt' }}>Tailor Tally — Cloth Allocation &amp; Orders Report</h2>
            <div style={{ fontSize: '7.5pt', color: '#475569', marginTop: '2px' }}>
              Generated: {new Date().toLocaleDateString('en-GB')} {new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} | Period: {(activeFilters.start_date || activeFilters.end_date) ? `${activeFilters.start_date || 'Earliest'} to ${activeFilters.end_date || 'Latest'}` : 'All Historical Orders'} | School: {activeFilters.school_name || 'All Schools'} | Tailor: {activeFilters.tailor_name || 'All Tailors'} | Product: {activeFilters.product_name || 'All Products'} | Status: {activeFilters.status_label || 'All Statuses'}
            </div>
          </div>

          {/* Section 1: Single Tailor Summary Table */}
          <div className="card mb-4 report-summary-card" style={{ padding: '1rem', border: '1px solid #e2e8f0' }}>
            <div className="flex justify-between items-center mb-3 report-section-header">
              <h2 style={{ margin: 0, fontSize: '1.05rem', color: '#0f172a', fontWeight: '700' }}>
                1. Tailor Orders &amp; Material Summary
              </h2>
              <span className="badge badge-neutral no-print" style={{ fontSize: '0.75rem' }}>
                {tailorsList.length} Tailor(s) Active
              </span>
            </div>

            {tailorsList.length === 0 ? (
              <div style={{ padding: '1.5rem', textAlign: 'center', color: '#94a3b8' }}>
                No tailor orders found for the selected filter.
              </div>
            ) : (
              <div className="table-responsive">
                <table className="report-table">
                  <thead>
                    <tr>
                      <th>Tailor Name</th>
                      <th style={{ textAlign: 'center' }}>Orders</th>
                      <th style={{ textAlign: 'right' }}>Cloth Given</th>
                      <th style={{ textAlign: 'right' }}>Req. (Ord)</th>
                      <th style={{ textAlign: 'right' }}>Used (Del)</th>
                      <th style={{ textAlign: 'right' }}>In Hand</th>
                      <th style={{ textAlign: 'center' }}>Garments (Del / Ord)</th>
                      <th style={{ textAlign: 'center' }}>Completion</th>
                      <th className="no-print" style={{ textAlign: 'center' }}>Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tailorsList.map((t) => {
                      const isExpanded = expandedTailors[t.tailor_id];
                      const inHand = t.cloth_in_hand ?? 0;
                      return (
                        <React.Fragment key={t.tailor_id}>
                          <tr>
                            <td>
                              <strong>{t.tailor_name}</strong>
                              {t.phone && (
                                <span className="no-print" style={{ fontSize: '0.75rem', color: '#64748b', marginLeft: '6px' }}>({t.phone})</span>
                              )}
                            </td>
                            <td style={{ textAlign: 'center' }}>{t.orders_count}</td>
                            <td style={{ textAlign: 'right', fontWeight: '600' }}>
                              {t.total_cloth_given.toFixed(2)} m
                            </td>
                            <td style={{ textAlign: 'right' }}>
                              {t.total_cloth_required.toFixed(2)} m
                            </td>
                            <td style={{ textAlign: 'right' }}>
                              {(t.total_cloth_used || 0).toFixed(2)} m
                            </td>
                            <td
                              style={{
                                textAlign: 'right',
                                fontWeight: '700',
                                color: inHand >= 0 ? '#16a34a' : '#dc2626'
                              }}
                            >
                              {formatSignedMeters(inHand)}
                            </td>
                            <td style={{ textAlign: 'center' }}>
                              <strong>{t.total_pieces_delivered}</strong> / {t.total_pieces_ordered}
                            </td>
                            <td style={{ textAlign: 'center' }}>
                              <span
                                className={`badge ${
                                  t.completion_percentage >= 100
                                    ? 'badge-success'
                                    : t.completion_percentage > 0
                                    ? 'badge-warning'
                                    : 'badge-neutral'
                                }`}
                              >
                                {t.completion_percentage}%
                              </span>
                            </td>
                            <td className="no-print" style={{ textAlign: 'center' }}>
                              <button
                                className="btn secondary"
                                style={{ padding: '0.2rem 0.5rem', fontSize: '0.72rem' }}
                                onClick={() => toggleTailorOrders(t.tailor_id)}
                              >
                                {isExpanded ? 'Hide' : 'Orders'}
                              </button>
                            </td>
                          </tr>

                          {/* Expandable Order Breakdown for Tailor (Screen Only) */}
                          {isExpanded && (
                            <tr className="no-print">
                              <td colSpan={9} style={{ background: '#f8fafc', padding: '8px 12px' }}>
                                <div style={{ fontWeight: '600', marginBottom: '4px', fontSize: '0.8rem', color: '#475569' }}>
                                  Assigned Orders for {t.tailor_name}:
                                </div>
                                <table className="report-subtable">
                                  <thead>
                                    <tr>
                                      <th>Order</th>
                                      <th>Slip</th>
                                      <th>Date</th>
                                      <th>Schools</th>
                                      <th>Status</th>
                                      <th style={{ textAlign: 'right' }}>Cloth Given</th>
                                      <th style={{ textAlign: 'right' }}>Req. (Ord)</th>
                                      <th style={{ textAlign: 'right' }}>Used (Del)</th>
                                      <th style={{ textAlign: 'right' }}>In Hand</th>
                                      <th style={{ textAlign: 'center' }}>Pieces (Del / Ord)</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {t.orders.map((ord) => {
                                      const ordInHand = ord.cloth_in_hand ?? (ord.cloth_given - (ord.cloth_used || 0));
                                      return (
                                        <tr key={ord.order_id}>
                                          <td>
                                            <Link to={`/orders/${ord.order_id}`} style={{ color: '#2563eb', fontWeight: '600' }}>
                                              #{ord.order_id}
                                            </Link>
                                          </td>
                                          <td>{ord.slip_no}</td>
                                          <td>{ord.created_at}</td>
                                          <td>{ord.schools.join(', ') || '-'}</td>
                                          <td>
                                            <span className={`badge ${ord.status === 'Completed' ? 'badge-success' : ord.status === 'In Progress' ? 'badge-warning' : 'badge-neutral'}`}>
                                              {ord.status}
                                            </span>
                                          </td>
                                          <td style={{ textAlign: 'right' }}>{ord.cloth_given.toFixed(2)} m</td>
                                          <td style={{ textAlign: 'right' }}>{ord.cloth_required.toFixed(2)} m</td>
                                          <td style={{ textAlign: 'right' }}>{(ord.cloth_used || 0).toFixed(2)} m</td>
                                          <td style={{ textAlign: 'right', fontWeight: '600', color: ordInHand >= 0 ? '#16a34a' : '#dc2626' }}>
                                            {formatSignedMeters(ordInHand)}
                                          </td>
                                          <td style={{ textAlign: 'center' }}>{ord.pieces_delivered} / {ord.pieces_ordered}</td>
                                        </tr>
                                      );
                                    })}
                                  </tbody>
                                </table>
                              </td>
                            </tr>
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                  {/* Total Row */}
                  <tfoot>
                    <tr style={{ background: '#f1f5f9', fontWeight: '700', borderTop: '2px solid #cbd5e1' }}>
                      <td>Total</td>
                      <td style={{ textAlign: 'center' }}>{overall.total_orders || 0}</td>
                      <td style={{ textAlign: 'right' }}>{(overall.total_cloth_given || 0).toFixed(2)} m</td>
                      <td style={{ textAlign: 'right' }}>{(overall.total_cloth_required || 0).toFixed(2)} m</td>
                      <td style={{ textAlign: 'right' }}>{(overall.total_cloth_used || 0).toFixed(2)} m</td>
                      <td
                        style={{
                          textAlign: 'right',
                          color: (overall.net_cloth_in_hand || 0) >= 0 ? '#16a34a' : '#dc2626'
                        }}
                      >
                        {formatSignedMeters(overall.net_cloth_in_hand || 0)}
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        {overall.total_pieces_delivered || 0} / {overall.total_pieces_ordered || 0}
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        {overall.total_pieces_ordered
                          ? Math.round(((overall.total_pieces_delivered || 0) / overall.total_pieces_ordered) * 100)
                          : 0}%
                      </td>
                      <td className="no-print">-</td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            )}
          </div>

          {/* Section 2 (Screen Only): School Breakdown Cards with Per-Product Subtotals */}
          <div className="mb-4 screen-only">
            <div className="flex justify-between items-center mb-3">
              <h2 style={{ margin: 0, fontSize: '1.05rem', color: '#0f172a', fontWeight: '700' }}>
                2. School Breakdown &amp; Allocations
              </h2>
              <span className="badge badge-neutral" style={{ fontSize: '0.75rem' }}>
                {schoolsList.length} School Group(s)
              </span>
            </div>

            {schoolsList.length === 0 ? (
              <div className="card" style={{ padding: '1.5rem', textAlign: 'center', color: '#94a3b8' }}>
                No school items found matching the selected filter.
              </div>
            ) : (
              schoolsList.map((school) => {
                const groups = school.product_groups || [];
                const schoolInHand = school.cloth_in_hand ?? 0;
                return (
                  <div key={school.school_id ?? 'unassigned'} className="card mb-3" style={{ padding: '0.85rem', border: '1px solid #e2e8f0' }}>
                    {/* School Header */}
                    <div className="flex justify-between items-center flex-wrap gap-2 pb-2 mb-2" style={{ borderBottom: '1px solid #f1f5f9' }}>
                      <div className="flex items-center gap-2">
                        <span style={{ fontSize: '1rem', fontWeight: '700', color: '#1e293b' }}>
                          🏫 {school.school_name}
                        </span>
                        <span className="badge badge-neutral" style={{ fontSize: '0.72rem' }}>
                          {school.total_orders} Orders
                        </span>
                      </div>

                      <div className="flex items-center flex-wrap gap-3 text-xs" style={{ color: '#475569' }}>
                        <span>Tailors: <strong>{school.tailors_involved.join(', ') || '-'}</strong></span>
                        <span>Given: <strong>{school.total_cloth_given.toFixed(2)} m</strong></span>
                        <span>Req: <strong>{school.total_cloth_required.toFixed(2)} m</strong></span>
                        <span>Used: <strong>{(school.total_cloth_used || 0).toFixed(2)} m</strong></span>
                        <span>
                          In Hand:{' '}
                          <strong style={{ color: schoolInHand >= 0 ? '#16a34a' : '#dc2626' }}>
                            {formatSignedMeters(schoolInHand)}
                          </strong>
                        </span>
                      </div>
                    </div>

                    {/* School Items Table grouped by Order + Product */}
                    <div className="table-responsive">
                      <table className="report-table">
                        <thead>
                          <tr>
                            <th>Order</th>
                            <th>Date</th>
                            <th>Tailor</th>
                            <th>Product &amp; Size</th>
                            <th style={{ textAlign: 'center' }}>Qty (Del / Ord)</th>
                            <th style={{ textAlign: 'right' }}>Cloth Given</th>
                            <th style={{ textAlign: 'right' }}>Req. (Ord)</th>
                            <th style={{ textAlign: 'right' }}>Used (Del)</th>
                            <th style={{ textAlign: 'right' }}>In Hand</th>
                            <th style={{ textAlign: 'center' }}>Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {groups.map((grp) => (
                              <React.Fragment key={grp.group_key}>
                                {grp.items.map((item) => (
                                  <tr key={item.line_id}>
                                    <td>
                                      <Link to={`/orders/${item.order_id}`} style={{ color: '#2563eb', fontWeight: '600' }}>
                                        #{item.order_id}
                                      </Link>
                                      {item.slip_no && (
                                        <span style={{ color: '#64748b', fontSize: '0.75rem', marginLeft: '4px' }}>
                                          ({item.slip_no})
                                        </span>
                                      )}
                                    </td>
                                    <td style={{ fontSize: '0.8rem', color: '#64748b' }}>{item.order_date}</td>
                                    <td>{item.tailor_name}</td>
                                    <td>
                                      <strong>{item.product_name}</strong> - {item.size_label}
                                      {item.fabric_width_inches && (
                                        <span style={{ fontSize: '0.72rem', color: '#64748b', marginLeft: '4px' }}>
                                          ({item.fabric_width_inches}")
                                        </span>
                                      )}
                                    </td>
                                    <td style={{ textAlign: 'center' }}>
                                      <strong>{item.delivered_qty}</strong> / {item.quantity}
                                    </td>
                                    <td style={{ textAlign: 'right', fontWeight: '600' }}>
                                      {item.given_cloth !== null ? `${item.given_cloth.toFixed(2)} ${formatUnit(item.unit)}` : '-'}
                                    </td>
                                    <td style={{ textAlign: 'right' }}>
                                      {item.total_material_req.toFixed(2)} {formatUnit(item.unit)}
                                    </td>
                                    <td style={{ textAlign: 'right' }}>
                                      {(item.cloth_used || 0).toFixed(2)} {formatUnit(item.unit)}
                                    </td>
                                    <td style={{ textAlign: 'right', color: '#94a3b8' }}>
                                      -
                                    </td>
                                    <td style={{ textAlign: 'center' }}>
                                      {(() => {
                                        const rowStatus = item.line_status || item.order_status;
                                        return (
                                          <span className={`badge ${rowStatus === 'Completed' ? 'badge-success' : rowStatus === 'In Progress' ? 'badge-warning' : 'badge-neutral'}`}>
                                            {rowStatus}
                                          </span>
                                        );
                                      })()}
                                    </td>
                                  </tr>
                                ))}

                                <tr className="product-subtotal-row" style={{ background: '#f8fafc', fontWeight: '600', borderTop: '1px solid #cbd5e1', borderBottom: '1.5px solid #cbd5e1' }}>
                                  <td colSpan={4} style={{ textAlign: 'right', color: '#334155', fontSize: '0.8rem' }}>
                                    Subtotal — {grp.product_name} (#{grp.order_id}):
                                  </td>
                                  <td style={{ textAlign: 'center' }}>
                                    {grp.total_pieces_delivered} / {grp.total_pieces_ordered}
                                  </td>
                                  <td style={{ textAlign: 'right' }}>
                                    {grp.has_given_cloth ? `${grp.total_cloth_given.toFixed(2)} ${formatUnit(grp.unit)}` : '-'}
                                  </td>
                                  <td style={{ textAlign: 'right' }}>
                                    {grp.total_cloth_required.toFixed(2)} {formatUnit(grp.unit)}
                                  </td>
                                  <td style={{ textAlign: 'right' }}>
                                    {grp.total_cloth_used.toFixed(2)} {formatUnit(grp.unit)}
                                  </td>
                                  <td
                                    style={{
                                      textAlign: 'right',
                                      fontWeight: '700',
                                      color: grp.has_given_cloth
                                        ? (grp.cloth_in_hand >= 0 ? '#16a34a' : '#dc2626')
                                        : '#94a3b8'
                                    }}
                                  >
                                    {grp.has_given_cloth ? formatSignedMeters(grp.cloth_in_hand, grp.unit) : '-'}
                                  </td>
                                  <td></td>
                                </tr>
                              </React.Fragment>
                          ))}
                        </tbody>
                        <tfoot>
                          <tr style={{ background: '#f1f5f9', fontWeight: '700', borderTop: '2px solid #cbd5e1' }}>
                            <td colSpan={4} style={{ textAlign: 'right' }}>School Total ({school.school_name}):</td>
                            <td style={{ textAlign: 'center' }}>{school.total_pieces_delivered} / {school.total_pieces_ordered}</td>
                            <td style={{ textAlign: 'right' }}>{school.total_cloth_given.toFixed(2)} m</td>
                            <td style={{ textAlign: 'right' }}>{school.total_cloth_required.toFixed(2)} m</td>
                            <td style={{ textAlign: 'right' }}>{(school.total_cloth_used || 0).toFixed(2)} m</td>
                            <td style={{ textAlign: 'right', color: schoolInHand >= 0 ? '#16a34a' : '#dc2626' }}>
                              {formatSignedMeters(schoolInHand)}
                            </td>
                            <td></td>
                          </tr>
                        </tfoot>
                      </table>
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Section 2 (Print Only): Single Compact Table for All Orders across Schools */}
          <div className="print-only report-print-section">
            <h2 style={{ margin: '6px 0 4px 0', fontSize: '9.5pt', color: '#0f172a', fontWeight: '700' }}>
              2. Detailed Allocations (All Orders)
            </h2>
            {allProductGroups.length === 0 ? (
              <div style={{ fontSize: '8pt', color: '#64748b' }}>
                No order items found matching the selected filter.
              </div>
            ) : (
              <table className="report-table report-print-compact-table">
                <thead>
                  <tr>
                    <th>School</th>
                    <th>Order</th>
                    <th>Date</th>
                    <th>Tailor</th>
                    <th>Product &amp; Size</th>
                    <th style={{ textAlign: 'center' }}>Qty (Del/Ord)</th>
                    <th style={{ textAlign: 'right' }}>Given</th>
                    <th style={{ textAlign: 'right' }}>Req. (Ord)</th>
                    <th style={{ textAlign: 'right' }}>Used (Del)</th>
                    <th style={{ textAlign: 'right' }}>In Hand</th>
                    <th style={{ textAlign: 'center' }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {allProductGroups.map((grp) => (
                      <React.Fragment key={grp.group_key}>
                        {grp.items.map((item) => (
                          <tr key={item.line_id}>
                            <td>{item.school_name}</td>
                            <td>
                              #{item.order_id}
                              {item.slip_no ? ` (${item.slip_no})` : ''}
                            </td>
                            <td>{item.order_date}</td>
                            <td>{item.tailor_name}</td>
                            <td>
                              <strong>{item.product_name}</strong> - {item.size_label}
                              {item.fabric_width_inches ? ` (${item.fabric_width_inches}")` : ''}
                            </td>
                            <td style={{ textAlign: 'center' }}>
                              {item.delivered_qty} / {item.quantity}
                            </td>
                            <td style={{ textAlign: 'right' }}>
                              {item.given_cloth !== null ? `${item.given_cloth.toFixed(2)} ${formatUnit(item.unit)}` : '-'}
                            </td>
                            <td style={{ textAlign: 'right' }}>
                              {item.total_material_req.toFixed(2)} {formatUnit(item.unit)}
                            </td>
                            <td style={{ textAlign: 'right' }}>
                              {(item.cloth_used || 0).toFixed(2)} {formatUnit(item.unit)}
                            </td>
                            <td style={{ textAlign: 'right' }}>
                              -
                            </td>
                            <td style={{ textAlign: 'center' }}>{item.line_status || item.order_status}</td>
                          </tr>
                        ))}
                        <tr className="product-subtotal-row">
                          <td colSpan={5} style={{ textAlign: 'right', fontWeight: '700' }}>
                            Subtotal: {grp.product_name} (#{grp.order_id})
                          </td>
                          <td style={{ textAlign: 'center', fontWeight: '700' }}>
                            {grp.total_pieces_delivered} / {grp.total_pieces_ordered}
                          </td>
                          <td style={{ textAlign: 'right', fontWeight: '700' }}>
                            {grp.has_given_cloth ? `${grp.total_cloth_given.toFixed(2)} ${formatUnit(grp.unit)}` : '-'}
                          </td>
                          <td style={{ textAlign: 'right', fontWeight: '700' }}>
                            {grp.total_cloth_required.toFixed(2)} {formatUnit(grp.unit)}
                          </td>
                          <td style={{ textAlign: 'right', fontWeight: '700' }}>
                            {grp.total_cloth_used.toFixed(2)} {formatUnit(grp.unit)}
                          </td>
                          <td style={{ textAlign: 'right', fontWeight: '700' }}>
                            {grp.has_given_cloth ? formatSignedMeters(grp.cloth_in_hand, grp.unit) : '-'}
                          </td>
                          <td></td>
                        </tr>
                      </React.Fragment>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="print-grand-total-row">
                    <td colSpan={5} style={{ textAlign: 'right', fontWeight: '700' }}>Grand Total:</td>
                    <td style={{ textAlign: 'center', fontWeight: '700' }}>
                      {overall.total_pieces_delivered || 0} / {overall.total_pieces_ordered || 0}
                    </td>
                    <td style={{ textAlign: 'right', fontWeight: '700' }}>
                      {(overall.total_cloth_given || 0).toFixed(2)} m
                    </td>
                    <td style={{ textAlign: 'right', fontWeight: '700' }}>
                      {(overall.total_cloth_required || 0).toFixed(2)} m
                    </td>
                    <td style={{ textAlign: 'right', fontWeight: '700' }}>
                      {(overall.total_cloth_used || 0).toFixed(2)} m
                    </td>
                    <td style={{ textAlign: 'right', fontWeight: '700' }}>
                      {formatSignedMeters(overall.net_cloth_in_hand || 0)}
                    </td>
                    <td></td>
                  </tr>
                </tfoot>
              </table>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
