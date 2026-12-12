# Frontend snapshot — src/api/types.ts

Reference only. Check the live client before making contract changes.

```typescript
/**
 * Data contract between the frontend and the backend.
 * Every size is in centimetres, every price in ILS (shekels).
 * Keep this file in sync with API_CONTRACT.md.
 */

// ---------- Room input ----------

/** Walls as seen on the 2D plan (top view). */
export type Wall = 'top' | 'bottom' | 'left' | 'right';

export interface Opening {
  id: string;
  kind: 'door' | 'window';
  wall: Wall;
  /** Distance from the wall's starting corner: top/bottom walls measure from the LEFT corner, left/right walls from the TOP corner. */
  offsetCm: number;
  widthCm: number;
}

export interface FixedElement {
  id: string;
  /** Free text, e.g. "عمود في الزاوية" */
  label: string;
  wall: Wall | null;
}

export interface RoomInfo {
  /** Version 1 supports rectangular rooms only. */
  shape: 'rectangle';
  /** Horizontal side of the plan (left to right). */
  lengthCm: number;
  /** Vertical side of the plan (top to bottom). */
  widthCm: number;
  heightCm: number | null;
  openings: Opening[];
  fixedElements: FixedElement[];
}

export type FurnitureType =
  | 'sofa'
  | 'armchair'
  | 'coffee_table'
  | 'side_table'
  | 'tv_unit'
  | 'cabinet'
  | 'bookshelf'
  | 'dining_table'
  | 'rug'
  | 'other';

export type FurnitureDecision = 'keep' | 'move' | 'replace';

export interface ExistingFurniture {
  id: string;
  type: FurnitureType;
  label: string;
  widthCm: number | null;
  depthCm: number | null;
  /** True when the user said they don't know the size. The backend must not treat it as exact. */
  dimsUnknown: boolean;
  decision: FurnitureDecision;
}

export type Goal = 'more_space' | 'more_seating' | 'family_guests' | 'tv_focus' | 'reading_storage';

export type Style = 'modern' | 'simple' | 'classic' | 'warm';

export interface Preferences {
  /** null when noBudget is true */
  budgetMaxIls: number | null;
  noBudget: boolean;
  odaOnly: boolean;
  styles: Style[];
  colors: string[];
  /** Products or pieces the user does not want to buy */
  avoid: string;
}

export interface RoomRequest {
  photoIds: string[];
  room: RoomInfo;
  furniture: ExistingFurniture[];
  goal: Goal;
  usage: {
    hasKids: boolean;
    receivesGuests: boolean;
    keepWalkway: boolean;
    notes: string;
  };
  preferences: Preferences;
}

// ---------- Step 1 response: what the assistant understood ----------

export interface DetectedItem {
  id: string;
  /** e.g. "نافذة على الجدار الأيسر" */
  label: string;
  /** Short explanation of where it was seen */
  note: string;
  confidence: 'high' | 'low';
}

export interface FollowUpQuestion {
  id: string;
  text: string;
  kind: 'number' | 'choice' | 'text';
  unit?: string;
  options?: string[];
}

export interface Understanding {
  analysisId: string;
  summary: string;
  detectedItems: DetectedItem[];
  questions: FollowUpQuestion[];
}

// ---------- Step 2 request: user confirmation ----------

export interface ConfirmRequest {
  confirmations: { itemId: string; status: 'confirmed' | 'rejected' }[];
  answers: { questionId: string; value: string }[];
}

// ---------- Step 2 response: the result ----------

export type PlanItemKind = 'kept' | 'moved' | 'new' | 'removed';

export interface PlanItem {
  id: string;
  label: string;
  kind: PlanItemKind;
  /** Top-left corner from the room's top-left corner */
  xCm: number;
  yCm: number;
  widthCm: number;
  depthCm: number;
  /** True when the size came from an estimate, not from the user or the catalog */
  approximate: boolean;
  /** Set when the piece is a suggested catalog product */
  productId?: string;
}

export interface Plan {
  lengthCm: number;
  widthCm: number;
  openings: Opening[];
  items: PlanItem[];
}

export interface Recommendation {
  id: string;
  title: string;
  detail: string;
}

export interface ComparisonRow {
  label: string;
  current: string;
  proposed: string;
}

export type Availability = 'in_stock' | 'made_to_order' | 'out_of_stock';

export interface Product {
  id: string;
  name: string;
  category: string;
  imageUrl: string | null;
  widthCm: number;
  depthCm: number;
  heightCm: number;
  priceIls: number;
  oldPriceIls: number | null;
  colors: string[];
  availability: Availability;
}

export interface ProductSuggestion {
  product: Product;
  /** Why this product fits the user's need */
  reason: string;
  /** Result of the size check against the room */
  fitNote: string;
  fits: boolean;
}

export interface Warning {
  id: string;
  level: 'info' | 'warn';
  text: string;
}

export interface RoomResult {
  analysisId: string;
  problemSummary: string;
  recommendations: Recommendation[];
  currentPlan: Plan;
  proposedPlan: Plan;
  comparison: ComparisonRow[];
  suggestions: ProductSuggestion[];
  warnings: Warning[];
}

```
