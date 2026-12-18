export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

const FIELD_LABELS = {
    quantity_delivered: "Delivery quantity",
    quantity: "Quantity",
    tailor_id: "Tailor",
    product_id: "Product",
    size_id: "Size",
    school_id: "School",
    order_lines: "Order items",
    given_cloth: "Given cloth",
    date_delivered: "Delivery date",
    created_at: "Order date",
    slip_no: "Slip No.",
};

function formatApiErrorDetail(detail) {
    if (!detail) return "";
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
        const messages = detail
            .map((item) => {
                if (typeof item === "string") return item;
                if (item && typeof item === "object") {
                    const loc = Array.isArray(item.loc) ? item.loc : [];
                    const rawField = loc.filter((p) => p !== "body" && typeof p === "string").slice(-1)[0];
                    const label = rawField
                        ? (FIELD_LABELS[rawField] || rawField.replace(/_/g, " "))
                        : "";
                    const msg = item.msg || "Invalid value";
                    return label ? `${label}: ${msg}` : msg;
                }
                return "";
            })
            .filter(Boolean);
        if (messages.length > 0) return messages.join(". ");
    }
    return JSON.stringify(detail);
}

export async function fetchAPI(endpoint, options = {}) {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...options.headers,
        },
    });

    if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        const errorMessage = formatApiErrorDetail(errorData.detail);
        throw new Error(errorMessage || `Request failed (${response.status} ${response.statusText})`);
    }

    return response.json();
}
