const previewEventId = "preview-event";
const today = new Date();
const timestamp = (hoursAgo) =>
  new Date(today.getTime() - hoursAgo * 60 * 60 * 1000).toISOString();

export const isPreviewMode =
  import.meta.env.VITE_DEMO === "1" ||
  (import.meta.env.DEV &&
  new URLSearchParams(window.location.search).get("preview") === "1");

export const previewUser = {
  user_id: "preview-manager",
  username: "Tom Foolery",
  role: "MANAGER",
  permissions: [
    "VIEW_EVENTS",
    "MANAGE_EVENTS",
    "VIEW_REPORTS",
    "MANAGE_STOCK",
    "RECORD_ACTIVITY",
    "VIEW_NOTIFICATIONS",
    "RECEIVE_NOTIFICATIONS",
  ],
};

export const previewEvents = [
  {
    event_id: previewEventId,
    name: "Merchandise Open Day",
    status: "OPEN",
    archived_at: null,
  },
];

export const previewSnapshot = {
  event: {
    event_id: previewEventId,
    name: "Merchandise Open Day",
    status: "OPEN",
    archived_at: null,
    low_stock_threshold: 8,
    notification_team_id: null,
  },
  products: [
    {
      sku: "ACME-TEE-BLK-S",
      name: "ACME Logo T-shirt",
      variant: "Black / Small",
      description: "",
      barcode: "200000000001",
    },
    {
      sku: "ACME-TEE-BLK-M",
      name: "ACME Logo T-shirt",
      variant: "Black / Medium",
      description: "",
      barcode: "200000000002",
    },
    {
      sku: "ARENA-HOOD-M",
      name: "Arena Hoodie",
      variant: "Navy / Medium",
      description: "",
      barcode: "200000000014",
    },
    {
      sku: "BEANIE-GRY",
      name: "Knit Beanie",
      variant: "Grey / One size",
      description: "",
      barcode: "200000000027",
    },
  ],
  locations: [
    { location_id: "STOCKROOM", name: "Main stockroom" },
    { location_id: "ARENA", name: "Arena stand" },
    { location_id: "FOYER", name: "Foyer shop" },
  ],
  opening_stock: [],
  movements: [
    {
      movement_id: "preview-movement-1",
      timestamp: timestamp(1),
      sku: "ACME-TEE-BLK-M",
      from_location: "STOCKROOM",
      to_location: "ARENA",
      quantity: 12,
      notes: "Pre-event top-up",
      created_by: "Alex Morgan",
    },
    {
      movement_id: "preview-movement-2",
      timestamp: timestamp(4),
      sku: "ARENA-HOOD-M",
      from_location: "STOCKROOM",
      to_location: "FOYER",
      quantity: 6,
      notes: "",
      created_by: "Sam Taylor",
    },
    {
      movement_id: "preview-movement-3",
      timestamp: timestamp(7),
      sku: "BEANIE-GRY",
      from_location: "FOYER",
      to_location: "ARENA",
      quantity: 4,
      notes: "Rebalanced display stock",
      created_by: "Alex Morgan",
    },
  ],
  sales: [
    {
      sale_id: "preview-sale-1",
      timestamp: timestamp(0.5),
      sku: "ACME-TEE-BLK-S",
      location_id: "ARENA",
      quantity: 3,
      notes: "",
      created_by: "Sam Taylor",
    },
    {
      sale_id: "preview-sale-2",
      timestamp: timestamp(2),
      sku: "ARENA-HOOD-M",
      location_id: "FOYER",
      quantity: 2,
      notes: "",
      created_by: "Alex Morgan",
    },
    {
      sale_id: "preview-sale-3",
      timestamp: timestamp(5),
      sku: "BEANIE-GRY",
      location_id: "ARENA",
      quantity: 1,
      notes: "",
      created_by: "Sam Taylor",
    },
  ],
  requests: [
    {
      request_id: "REQ-1048",
      timestamp: timestamp(0.75),
      requesting_location: "ARENA",
      sku: "ACME-TEE-BLK-S",
      quantity: 10,
      status: "PENDING",
      notes: "Popular size running low",
      fulfilled_from: null,
      created_by: "Sam Taylor",
      fulfilled_by: null,
    },
    {
      request_id: "REQ-1047",
      timestamp: timestamp(6),
      requesting_location: "FOYER",
      sku: "ARENA-HOOD-M",
      quantity: 4,
      status: "FULFILLED",
      notes: "",
      fulfilled_from: "STOCKROOM",
      created_by: "Alex Morgan",
      fulfilled_by: "Alex Morgan",
    },
  ],
  stock: {
    STOCKROOM: {
      "ACME-TEE-BLK-S": 54,
      "ACME-TEE-BLK-M": 42,
      "ARENA-HOOD-M": 23,
      "BEANIE-GRY": 31,
    },
    ARENA: {
      "ACME-TEE-BLK-S": 7,
      "ACME-TEE-BLK-M": 18,
      "ARENA-HOOD-M": 9,
      "BEANIE-GRY": 5,
    },
    FOYER: {
      "ACME-TEE-BLK-S": 14,
      "ACME-TEE-BLK-M": 11,
      "ARENA-HOOD-M": 12,
      "BEANIE-GRY": 16,
    },
  },
  notifications: [
    {
      notification_id: "preview-notification-1",
      kind: "LOW_STOCK",
      message: "Arena stand is low on ACME Logo T-shirt · Black / Small.",
      created_at: timestamp(0.8),
      read_at: null,
    },
    {
      notification_id: "preview-notification-2",
      kind: "REQUEST",
      message: "New stock request from Arena stand.",
      created_at: timestamp(1),
      read_at: null,
    },
  ],
  event_history: [],
  closing_counts: [
    {
      count_id: "preview-count-1",
      location_id: "FOYER",
      sku: "ARENA-HOOD-M",
      expected_quantity: 12,
      physical_quantity: 11,
      variance: -1,
      timestamp: timestamp(3),
      notes: "One item held back for exchange",
      created_by: "Alex Morgan",
    },
  ],
  low_stock: [
    { location_id: "ARENA", sku: "ACME-TEE-BLK-S", quantity: 7 },
    { location_id: "ARENA", sku: "BEANIE-GRY", quantity: 5 },
  ],
  current_user: previewUser,
};
