import React, { useEffect, useState } from 'react';
import { API_BASE_URL, fetchAPI } from '../api';
import { useNotification } from '../components/Notification';

export default function MasterData() {
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedProduct, setSelectedProduct] = useState(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [isAddingProduct, setIsAddingProduct] = useState(false);
  const [newProductName, setNewProductName] = useState("");
  const { showToast } = useNotification();

  useEffect(() => {
    loadProducts();
  }, []);

  async function loadProducts() {
    setLoading(true);
    try {
      const data = await fetchAPI('/master-data/products');
      // Extra safety: sort alphabetically by name
      const sortedData = [...data].sort((a, b) => a.name.localeCompare(b.name));
      setProducts(sortedData);
      
      if (sortedData.length > 0 && !selectedProduct) {
        setSelectedProduct(sortedData[0]);
      } else if (selectedProduct) {
        const updated = sortedData.find(p => p.id === selectedProduct.id);
        setSelectedProduct(updated || sortedData[0] || null);
      }
    } catch (e) {
      console.error(e);
      showToast("Failed to load products", "error");
    } finally {
      setLoading(false);
    }
  }

  async function handleCreateProduct() {
    if (!newProductName.trim()) return;
    try {
      const newP = await fetchAPI('/master-data/products', {
        method: 'POST',
        body: JSON.stringify({ name: newProductName, category: 'General' })
      });
      const newProduct = { ...newP, sizes: [] };
      setProducts(prev => {
          const updated = [...prev, newProduct];
          return updated.sort((a, b) => a.name.localeCompare(b.name));
      });
      setNewProductName("");
      setIsAddingProduct(false);
      setSelectedProduct(newProduct);
      showToast("Product created successfully", "success");
    } catch (e) {
      showToast("Could not create product: " + e.message, "error");
    }
  }

  async function handleFileUpload(e) {
    if (!e.target.files || e.target.files.length === 0) return;
    const file = e.target.files[0];
    const formData = new FormData();
    formData.append('file', file);
    
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/master-data/upload`, {
        method: 'POST',
        body: formData,
      });
      
      if (!response.ok) {
          const error = await response.json().catch(() => ({}));
          throw new Error(error.detail || "Upload failed");
      }
      
      showToast('Upload successful!', 'success');
      loadProducts();
    } catch (err) {
      console.error(err);
      showToast(err.message || 'Upload failed', 'error');
    } finally {
      setLoading(false);
      // Reset input value to allow re-uploading the same file
      if (e.target) e.target.value = '';
    }
  }

  const filteredProducts = products.filter(p => 
    p.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="master-data-container">
      {/* Sidebar */}
      <div className="sidebar">
        <div className="sidebar-header">
          <input 
            className="input" 
            placeholder="Search products..." 
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            style={{ marginBottom: isAddingProduct ? '1rem' : 0 }}
          />
          {isAddingProduct ? (
            <div className="flex gap-2">
              <input 
                className="input" 
                placeholder="Product Name" 
                value={newProductName} 
                autoFocus
                onChange={e => setNewProductName(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleCreateProduct()}
              />
              <button className="btn success" onClick={handleCreateProduct}>Add</button>
              <button className="btn-ghost" onClick={() => setIsAddingProduct(false)}>✕</button>
            </div>
          ) : (
            <button 
              className="btn" 
              style={{ width: '100%', marginTop: '0.75rem' }} 
              onClick={() => setIsAddingProduct(true)}
            >
              + Add Product
            </button>
          )}

          <div style={{ marginTop: '0.75rem', borderTop: '1px solid #e5e7eb', paddingTop: '1rem' }}>
            <label className="btn secondary" style={{ width: '100%', display: 'block', textAlign: 'center', cursor: 'pointer' }}>
               ↑ Upload CSV/Excel
              <input 
                type="file" 
                hidden 
                accept=".csv, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/vnd.ms-excel"
                onChange={handleFileUpload}
              />
            </label>
          </div>
        </div>
        <div className="sidebar-content">
          {loading ? (
            <div style={{ padding: '1rem', textAlign: 'center' }}>Loading products...</div>
          ) : filteredProducts.length === 0 ? (
            <div style={{ padding: '2rem', textAlign: 'center', color: '#9ca3af' }}>
              No products found
            </div>
          ) : (
            filteredProducts.map(product => (
              <div 
                key={product.id} 
                className={`product-item ${selectedProduct?.id === product.id ? 'active' : ''}`}
                onClick={() => setSelectedProduct(product)}
              >
                <h4>{product.name}</h4>
                <p>{product.sizes?.length || 0} Sizes</p>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Main Content */}
      <div className="details-panel">
        {selectedProduct ? (
          <ProductDetails 
            key={selectedProduct.id}
            product={selectedProduct} 
            onRefresh={loadProducts} 
          />
        ) : (
          <div className="empty-state">
            <h3>Select a product to view details</h3>
            <p>Upload a CSV/Excel file to update material rules.</p>
          </div>
        )}
      </div>
    </div>
  );
}

function ProductDetails({ product, onRefresh }) {
  const { showToast, showConfirm } = useNotification();
  const [isAddingSize, setIsAddingSize] = useState(false);
  const [newSizeLabel, setNewSizeLabel] = useState("");

  const handleAddSize = async () => {
    if (!newSizeLabel.trim()) return;
    try {
      await fetchAPI(`/master-data/products/${product.id}/sizes`, {
        method: 'POST',
        body: JSON.stringify({ 
          label: newSizeLabel, 
          order_index: product.sizes.length 
        })
      });
      setNewSizeLabel("");
      setIsAddingSize(false);
      onRefresh();
    } catch (err) {
      showToast(err.message || "Failed to add size", "error");
    }
  };

  const handleDelete = () => {
    showConfirm(
      "Delete Product",
      `Are you sure you want to delete ${product.name}? This cannot be undone.`,
      async () => {
        try {
          await fetchAPI(`/master-data/products/${product.id}`, { method: 'DELETE' });
          showToast("Product deleted successfully", "success");
          onRefresh();
        } catch (e) {
          showToast(e.message || "Failed to delete product. It may be in use.", "error");
        }
      }
    );
  };

  return (
    <>
      <div className="details-header">
        <div>
          <h2 style={{ margin: 0 }}>{product.name}</h2>
          <span className="badge">{product.category || 'General'}</span>
        </div>
        <div className="flex gap-2">
          <button className="btn danger" onClick={handleDelete}>Delete</button>
        </div>
      </div>
      
      <div className="details-content">
        <div className="section-title">
          <span>Sizes & Material Rules</span>
          <div className="flex gap-2 items-center">
            {isAddingSize ? (
              <div className="flex gap-1">
                <input 
                  className="input" 
                  placeholder="New Size (e.g. 40)" 
                  style={{ width: '150px', padding: '0.25rem 0.5rem' }} 
                  value={newSizeLabel}
                  onChange={e => setNewSizeLabel(e.target.value)}
                  onKeyDown={e => e.key === 'Enter' && handleAddSize()}
                />
                <button className="btn success" style={{ padding: '0.25rem 0.5rem' }} onClick={handleAddSize}>Add</button>
                <button className="btn-ghost" onClick={() => setIsAddingSize(false)}>✕</button>
              </div>
            ) : (
              <button className="btn" style={{ padding: '0.25rem 0.5rem', fontSize: '0.875rem' }} onClick={() => setIsAddingSize(true)}>+ Add Size</button>
            )}
          </div>
        </div>

        {product?.sizes?.length === 0 ? (
          <div className="empty-state" style={{ height: '200px' }}>
            <p>No sizes defined for this product.</p>
          </div>
        ) : (
          <table className="rules-table">
            <thead>
              <tr>
                <th style={{ width: '100px' }}>Size</th>
                <th>Material Rules</th>
              </tr>
            </thead>
            <tbody>
              {product?.sizes.map((size) => (
                <tr key={size.id} className="rule-row">
                  <td style={{ fontWeight: '600' }}>{size.label}</td>
                  <td>
                    <div className="flex flex-col gap-2">
                      {size.material_rules?.map((rule, ruleIdx) => (
                        <div key={rule.id || ruleIdx} className="flex gap-2 items-center">
                          <div className="badge primary">
                            {rule.fabric_width_inches ? `${rule.fabric_width_inches}" Width: ` : 'Any Width: '}
                            {rule.length_required} {rule.unit}
                          </div>
                        </div>
                      ))}
                      {(!size.material_rules || size.material_rules.length === 0) && (
                        <span style={{ color: 'var(--danger-color)', fontSize: '0.875rem' }}>No rules</span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
