import {
  Component,
  OnInit,
  computed,
  effect,
  inject,
  signal,
} from "@angular/core";
import { ActivatedRoute, Router, RouterLink } from "@angular/router";
import { CommonModule } from "@angular/common";
import {
  FormsModule,
  ReactiveFormsModule,
  FormBuilder,
  FormGroup,
  Validators,
  FormArray,
} from "@angular/forms";
import { CatalogService } from "../../core/services/catalog.service";
import { CommerceAdminService } from "../../core/services/commerce-admin.service";
import { AIService } from "../../core/services/ai.service";
import { ProductCopyResponse, ProductCopyTone } from "../../core/models/ai.models";
import { TenantContextService } from "../../core/services/tenant-context.service";
import {
  Category,
  ProductCreateRequest,
  ProductDetail,
  ProductUpdateRequest,
} from "../../core/models/catalog.models";
import { Supplier } from "../../core/models/commerce.models";
import { MediaUrlPipe } from "../../shared/pipes/media-url.pipe";

@Component({
  selector: "app-store-admin-product-form",
  standalone: true,
  imports: [
    RouterLink,
    CommonModule,
    FormsModule,
    ReactiveFormsModule,
    MediaUrlPipe,
  ],
  template: `
    <div class="form-page-container">
      <div class="page-header">
        <div>
          <a [routerLink]="['/admin', storeSlug, 'products']" class="back-link">
            ← Back to Products
          </a>
          <h1 class="page-title">
            {{ isEditMode() ? "Edit Product" : "Create New Product" }}
          </h1>
          <p class="page-subtitle">
            Configure catalogue details, pricing, variants, and media for
            {{ storeSlug }}.
          </p>
        </div>

        <div class="header-actions">
          <a
            [routerLink]="['/admin', storeSlug, 'products']"
            class="btn btn-secondary"
          >
            Cancel
          </a>
          <button
            type="button"
            class="btn btn-primary"
            (click)="onSubmit()"
            [disabled]="isSubmitting() || form.invalid"
          >
            {{
              isSubmitting()
                ? "Saving..."
                : isEditMode()
                  ? "Update Product"
                  : "Create Product"
            }}
          </button>
        </div>
      </div>

      @if (errorMessage()) {
        <div class="alert alert-error">
          {{ errorMessage() }}
        </div>
      }

      <form [formGroup]="form" class="form-layout">
        <!-- Main Form Columns -->
        <div class="main-column">
          <!-- Card 1: Basic Information -->
          <div class="card form-card">
            <h2 class="card-title">General Information</h2>

            <div class="form-group">
              <label class="form-label" for="name">Product Name *</label>
              <input
                id="name"
                type="text"
                class="form-control"
                formControlName="name"
                placeholder="e.g. Apex Velocity Runner"
                (input)="onNameChange()"
              />
              @if (form.get("name")?.touched && form.get("name")?.invalid) {
                <span class="field-error">Product name is required.</span>
              }
            </div>

            <div class="form-group">
              <label class="form-label" for="slug">URL Slug *</label>
              <div class="slug-input-wrapper">
                <span class="slug-prefix">/products/</span>
                <input
                  id="slug"
                  type="text"
                  class="form-control slug-control"
                  formControlName="slug"
                  placeholder="apex-velocity-runner"
                />
              </div>
              @if (form.get("slug")?.touched && form.get("slug")?.invalid) {
                <span class="field-error"
                  >Slug must be lowercase alphanumeric and hyphens.</span
                >
              }
            </div>

            <div class="form-group">
              <label class="form-label" for="description">Description</label>
              <textarea
                id="description"
                rows="4"
                class="form-control"
                formControlName="description"
                placeholder="Provide a detailed description of the product features, materials, and benefits..."
              ></textarea>
            </div>

            <!-- Human-in-the-loop AI Copy & SEO Draft Assistant -->
            <div class="ai-copy-box">
              <div class="ai-copy-head">
                <div>
                  <strong>🤖 Draft Description &amp; SEO with AI</strong>
                  <span class="ai-copy-sub">Drafts only — review before applying. Never auto-saves.</span>
                </div>
                <div class="ai-copy-controls">
                  <select class="form-control ai-tone-select" [(ngModel)]="aiTone" [ngModelOptions]="{ standalone: true }">
                    <option value="professional">Professional</option>
                    <option value="persuasive">Persuasive</option>
                    <option value="playful">Playful</option>
                    <option value="luxury">Luxury</option>
                    <option value="concise">Concise</option>
                  </select>
                  <button
                    type="button"
                    class="btn btn-secondary btn-sm"
                    (click)="generateAIDraft()"
                    [disabled]="aiDraftLoading() || !(form.get('name')?.value || '').trim()"
                  >
                    {{ aiDraftLoading() ? "Drafting..." : "✨ Draft with AI" }}
                  </button>
                </div>
              </div>

              <div class="ai-copy-inputs">
                <input
                  type="text"
                  class="form-control"
                  [(ngModel)]="aiKeyFeatures"
                  [ngModelOptions]="{ standalone: true }"
                  placeholder="Optional key features (e.g. breathable mesh, 6-hour battery)"
                />
                <input
                  type="text"
                  class="form-control"
                  [(ngModel)]="aiAudience"
                  [ngModelOptions]="{ standalone: true }"
                  placeholder="Optional audience (e.g. daily runners)"
                />
              </div>

              @if (aiDraftError()) {
                <div class="field-error" style="margin-top: 0.5rem;">{{ aiDraftError() }}</div>
              }

              @if (aiDraft(); as d) {
                <div class="ai-draft-preview">
                  <div class="ai-draft-meta">
                    <span class="ai-draft-pill">{{ d.provider }} / {{ d.model }}</span>
                    @if (d.provider === "mock") {
                      <span class="ai-draft-pill demo">Demo Mode</span>
                    }
                    <span>{{ d.totalTokens }} tokens · \${{ d.estimatedCostUsd }}</span>
                  </div>
                  <p class="ai-draft-headline"><strong>{{ d.draft.headline }}</strong></p>
                  <p class="ai-draft-desc">{{ d.draft.description }}</p>
                  @if (d.draft.bulletHighlights.length > 0) {
                    <ul class="ai-draft-bullets">
                      @for (b of d.draft.bulletHighlights; track b) {
                        <li>{{ b }}</li>
                      }
                    </ul>
                  }
                  <div class="ai-seo-preview">
                    <div><strong>SEO Title:</strong> {{ d.draft.seoTitle }}</div>
                    <div><strong>SEO Meta:</strong> {{ d.draft.seoMetaDescription }}</div>
                    @if (d.draft.suggestedTags.length > 0) {
                      <div><strong>Tags:</strong> {{ d.draft.suggestedTags.join(", ") }}</div>
                    }
                  </div>
                  <div class="ai-draft-actions">
                    <button type="button" class="btn btn-primary btn-sm" (click)="applyAIDraft()">
                      Apply Description to Form
                    </button>
                    <button type="button" class="btn btn-secondary btn-sm" (click)="aiDraft.set(null)">
                      Dismiss
                    </button>
                  </div>
                </div>
              }
            </div>
          </div>

          <!-- Card 2: Variants & Stock -->
          <div class="card form-card">
            <div class="card-header-flex">
              <div>
                <h2 class="card-title">Product Variants</h2>
                <p class="card-subtitle">
                  Define sizes, colors, and specific inventory quantities.
                </p>
              </div>
              <button
                type="button"
                class="btn btn-secondary btn-sm"
                (click)="addVariantRow()"
              >
                + Add Variant
              </button>
            </div>

            <div class="variants-table-wrapper">
              <table class="variants-table">
                <thead>
                  <tr>
                    <th>SKU *</th>
                    <th>Variant Name *</th>
                    <th>
                      Price Override ({{ tenantContext.currencySymbol() }})
                    </th>
                    <th>Cost Price ({{ tenantContext.currencySymbol() }})</th>
                    <th>Stock Qty *</th>
                    @if (isDropshipMode()) {
                      <th>Supplier Sourcing</th>
                    }
                    <th style="width: 40px;"></th>
                  </tr>
                </thead>
                <tbody formArrayName="variants">
                  @for (
                    vGroup of variantsArray.controls;
                    track $index;
                    let i = $index
                  ) {
                    <tr [formGroupName]="i">
                      <td>
                        <input
                          type="text"
                          class="form-control form-control-sm"
                          formControlName="sku"
                          placeholder="APX-VEL-01"
                        />
                      </td>
                      <td>
                        <input
                          type="text"
                          class="form-control form-control-sm"
                          formControlName="name"
                          placeholder="Size 9 / Black"
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          step="0.01"
                          class="form-control form-control-sm"
                          formControlName="price"
                          placeholder="Optional"
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          step="0.01"
                          class="form-control form-control-sm"
                          formControlName="costPrice"
                          placeholder="Optional"
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          class="form-control form-control-sm"
                          formControlName="inventoryQuantity"
                          placeholder="0"
                        />
                        @if (isDropshipMode()) {
                          <label
                            class="switch-label"
                            style="margin-top:0.35rem;font-size:0.75rem;"
                          >
                            <input
                              type="checkbox"
                              formControlName="trackInventory"
                            />
                            <span>Track Local Qty</span>
                          </label>
                        }
                      </td>
                      @if (isDropshipMode()) {
                        <td>
                          <div
                            style="display:flex;flex-direction:column;gap:0.35rem;min-width:165px;"
                          >
                            <input
                              type="text"
                              class="form-control form-control-sm"
                              formControlName="supplierSku"
                              placeholder="Supplier SKU"
                            />
                            <input
                              type="number"
                              step="0.01"
                              class="form-control form-control-sm"
                              formControlName="supplierShippingCost"
                              [placeholder]="
                                'Supplier Ship (' +
                                tenantContext.currencySymbol() +
                                ')'
                              "
                            />
                            <input
                              type="url"
                              class="form-control form-control-sm"
                              formControlName="supplierProductUrl"
                              placeholder="https://supplier-link..."
                            />
                          </div>
                        </td>
                      }
                      <td>
                        @if (variantsArray.length > 1) {
                          <button
                            type="button"
                            class="btn-icon delete"
                            (click)="removeVariantRow(i)"
                            title="Remove variant"
                          >
                            ✕
                          </button>
                        }
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>

          <!-- Card 3: Images & Media -->
          <div class="card form-card">
            <h2 class="card-title">Media & Images</h2>
            <p class="card-subtitle">
              Upload product photos or paste an image link to showcase your item cleanly.
            </p>

            @if (uploadError()) {
              <div class="alert alert-error" style="margin-bottom:0.85rem;">
                {{ uploadError() }}
              </div>
            }

            <div class="upload-dropzone">
              <input
                type="file"
                id="fileUpload"
                (change)="onFileSelected($event)"
                [disabled]="isUploadingMedia()"
                accept="image/png,image/jpeg,image/webp,image/gif"
                class="file-input-hidden"
              />
              <label for="fileUpload" class="dropzone-label">
                <span class="upload-icon">{{ isUploadingMedia() ? '⏳' : '📷' }}</span>
                <span class="upload-prompt">
                  <strong>{{ isUploadingMedia() ? 'Uploading image...' : 'Click to upload an image' }}</strong>
                  @if (!isUploadingMedia()) { or drag and drop }
                </span>
                <span class="upload-hint">PNG, JPG, WEBP, GIF up to 5MB</span>
              </label>
            </div>

            <!-- Manual Image URL adder -->
            <div class="url-image-adder">
              <input
                type="text"
                [(ngModel)]="manualImageUrl"
                [ngModelOptions]="{ standalone: true }"
                placeholder="Or paste an https:// image URL..."
                class="form-control form-control-sm"
              />
              <button
                type="button"
                class="btn btn-secondary btn-sm"
                (click)="addManualImage()"
                [disabled]="!manualImageUrl"
              >
                Add Image
              </button>
            </div>

            <!-- Image previews -->
            @if (imageUrls().length > 0) {
              <div class="image-previews-grid">
                @for (imgUrl of imageUrls(); track $index; let i = $index) {
                  <div class="preview-tile" [class.is-primary]="i === 0" [class.is-broken]="brokenImageUrls()[imgUrl]">
                    @if (!brokenImageUrls()[imgUrl]) {
                      <img
                        [src]="imgUrl | mediaUrl"
                        alt="Product preview"
                        (error)="markPreviewBroken(imgUrl)"
                      />
                    } @else {
                      <div class="broken-preview-box" title="File missing on server — remove or replace it">
                        <span>⚠ Missing</span>
                      </div>
                    }
                    <button
                      type="button"
                      class="remove-img-btn"
                      (click)="removeImage(i)"
                      title="Remove image"
                    >
                      ✕
                    </button>
                    @if (i === 0) {
                      <span class="primary-badge">Cover</span>
                    } @else {
                      <button
                        type="button"
                        class="set-cover-btn"
                        (click)="setAsCover(i)"
                        title="Make this the main product cover image"
                      >
                        Set Cover
                      </button>
                    }
                  </div>
                }
              </div>
            }
          </div>
        </div>

        <!-- Sidebar Column -->
        <div class="side-column">
          <!-- Card: Status & Visibility -->
          <div class="card form-card">
            <h2 class="card-title">Visibility & Status</h2>

            <div class="checkbox-group">
              <label class="switch-label">
                <input type="checkbox" formControlName="isActive" />
                <span>Active (Available for purchase)</span>
              </label>
            </div>

            <div class="checkbox-group">
              <label class="switch-label">
                <input type="checkbox" formControlName="isFeatured" />
                <span>Featured on homepage</span>
              </label>
            </div>
          </div>

          <!-- Card: Category -->
          <div class="card form-card">
            <h2 class="card-title">Organization</h2>

            <div class="form-group">
              <label class="form-label" for="category">Category</label>
              <select
                id="category"
                class="form-control"
                formControlName="categoryId"
              >
                <option [ngValue]="null">No category</option>
                @for (c of categories(); track c.id) {
                  <option [value]="c.id">{{ c.name }}</option>
                }
              </select>
            </div>
          </div>

          @if (isDropshippingEnabled() || isDropshipMode()) {
            <div class="card form-card">
              <h2 class="card-title">🚚 Fulfillment &amp; Dropshipping</h2>

              <div class="form-group">
                <label class="form-label" for="fulfillmentType"
                  >Fulfillment Model</label
                >
                <select
                  id="fulfillmentType"
                  class="form-control"
                  formControlName="fulfillmentType"
                  (change)="onFulfillmentChange()"
                >
                  <option value="in_house">In-House Stocked Inventory</option>
                  <option value="dropship">🚚 Dropshipped by Supplier</option>
                </select>
              </div>

              @if (isDropshipMode()) {
                <div class="form-group">
                  <label class="form-label" for="supplierId"
                    >Assigned Supplier</label
                  >
                  <select
                    id="supplierId"
                    class="form-control"
                    formControlName="supplierId"
                  >
                    <option [ngValue]="null">Select a supplier...</option>
                    @for (s of suppliers(); track s.id) {
                      <option [value]="s.id">
                        {{ s.name }} ({{ s.defaultLeadTimeDays }}d lead)
                      </option>
                    }
                  </select>
                  @if (suppliers().length === 0) {
                    <span class="field-hint">
                      No suppliers configured yet — add one in
                      <a [routerLink]="['/admin', storeSlug, 'dropshipping']"
                        >Dropshipping Hub</a
                      >.
                    </span>
                  }
                </div>
              }
            </div>
          }

          <!-- Card: Pricing -->
          <div class="card form-card">
            <h2 class="card-title">Pricing</h2>

            <div class="form-group">
              <label class="form-label" for="basePrice">Base Price *</label>
              <div class="price-input-wrapper">
                <span class="currency-prefix">{{
                  tenantContext.currencySymbol()
                }}</span>
                <input
                  id="basePrice"
                  type="number"
                  step="0.01"
                  class="form-control price-control"
                  formControlName="basePrice"
                  placeholder="0.00"
                />
              </div>
              @if (
                form.get("basePrice")?.touched && form.get("basePrice")?.invalid
              ) {
                <span class="field-error"
                  >Base price is required and must be &ge; 0.</span
                >
              }
            </div>

            <div class="form-group">
              <label class="form-label" for="compareAtPrice"
                >Compare-At Price</label
              >
              <div class="price-input-wrapper">
                <span class="currency-prefix">{{
                  tenantContext.currencySymbol()
                }}</span>
                <input
                  id="compareAtPrice"
                  type="number"
                  step="0.01"
                  class="form-control price-control"
                  formControlName="compareAtPrice"
                  placeholder="0.00"
                />
              </div>
              <span class="field-hint"
                >Original price for showing discount strikes.</span
              >
            </div>

            <div class="form-group">
              <label class="form-label" for="costPrice"
                >Cost Price (COGS)</label
              >
              <div class="price-input-wrapper">
                <span class="currency-prefix">{{
                  tenantContext.currencySymbol()
                }}</span>
                <input
                  id="costPrice"
                  type="number"
                  step="0.01"
                  class="form-control price-control"
                  formControlName="costPrice"
                  placeholder="0.00"
                />
              </div>
              <span class="field-hint">
                Used to compute Gross Profit &amp; Margin in Analytics
                @if (estimatedMarginPct() !== null) {
                  — <strong>{{ estimatedMarginPct() }}% margin</strong>
                }
              </span>
            </div>

            <div class="form-group">
              <label class="form-label" for="currency">Currency</label>
              <input
                id="currency"
                type="text"
                class="form-control"
                formControlName="currency"
                [placeholder]="tenantContext.currencyCode()"
              />
            </div>
          </div>
        </div>
      </form>
    </div>
  `,
  styles: [
    `
      .form-page-container {
        max-width: 1100px;
        margin: 0 auto;
        padding-bottom: 3rem;
      }
      .page-header {
        display: flex;
        justify-content: space-between;
        align-items: flex-end;
        margin-bottom: 2rem;
        gap: 1rem;
        flex-wrap: wrap;
      }
      .back-link {
        font-size: 0.8125rem;
        color: #64748b;
        text-decoration: none;
        display: inline-block;
        margin-bottom: 0.5rem;
        font-weight: 500;
      }
      .back-link:hover {
        color: #0f172a;
      }
      .page-title {
        font-size: 1.75rem;
        font-weight: 800;
        color: #0f172a;
        letter-spacing: -0.025em;
        margin-bottom: 0.25rem;
      }
      .page-subtitle {
        font-size: 0.875rem;
        color: #64748b;
      }
      .header-actions {
        display: flex;
        flex-wrap: wrap;
        gap: 0.75rem;
      }

      .alert-error {
        background: #fef2f2;
        border: 1px solid #fecaca;
        color: #b91c1c;
        padding: 0.875rem 1rem;
        border-radius: 0.5rem;
        margin-bottom: 1.5rem;
        font-size: 0.875rem;
      }

      .form-layout {
        display: grid;
        grid-template-columns: 2fr 1fr;
        gap: 1.5rem;
        align-items: start;
      }
      @media (max-width: 860px) {
        .form-layout {
          grid-template-columns: 1fr;
        }
      }

      .main-column,
      .side-column {
        display: flex;
        flex-direction: column;
        gap: 1.5rem;
      }

      .form-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 0.75rem;
        padding: 1.5rem;
      }
      .card-title {
        font-size: 1.125rem;
        font-weight: 700;
        color: #0f172a;
        margin-bottom: 0.25rem;
      }
      .card-subtitle {
        font-size: 0.8125rem;
        color: #64748b;
        margin-bottom: 1.25rem;
      }
      .card-header-flex {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.75rem;
        margin-bottom: 1rem;
      }

      .form-group {
        margin-bottom: 1.25rem;
      }
      .form-group:last-child {
        margin-bottom: 0;
      }
      .form-label {
        display: block;
        font-size: 0.8125rem;
        font-weight: 600;
        color: #334155;
        margin-bottom: 0.35rem;
      }
      .field-hint {
        display: block;
        font-size: 0.75rem;
        color: #94a3b8;
        margin-top: 0.25rem;
      }
      .field-error {
        display: block;
        font-size: 0.75rem;
        color: #dc2626;
        margin-top: 0.25rem;
      }

      .slug-input-wrapper,
      .price-input-wrapper {
        display: flex;
        align-items: center;
      }
      .slug-prefix,
      .currency-prefix {
        background: #f1f5f9;
        border: 1px solid #cbd5e1;
        border-right: none;
        padding: 0.5rem 0.75rem;
        font-size: 0.875rem;
        color: #64748b;
        border-radius: 0.375rem 0 0 0.375rem;
      }
      .slug-control,
      .price-control {
        border-radius: 0 0.375rem 0.375rem 0;
      }

      .variants-table-wrapper {
        overflow-x: auto;
        -webkit-overflow-scrolling: touch;
      }
      .variants-table {
        width: 100%;
        min-width: 560px;
        border-collapse: collapse;
        font-size: 0.8125rem;
      }
      .variants-table th {
        text-align: left;
        padding: 0.5rem;
        color: #475569;
        font-weight: 600;
        border-bottom: 1px solid #e2e8f0;
      }
      .variants-table td {
        padding: 0.5rem;
        vertical-align: middle;
      }
      .form-control-sm {
        padding: 0.35rem 0.5rem;
        font-size: 0.8125rem;
      }

      .upload-dropzone {
        border: 2px dashed #cbd5e1;
        border-radius: 0.5rem;
        padding: 1.5rem;
        text-align: center;
        background: #f8fafc;
        margin-bottom: 1rem;
        cursor: pointer;
        transition: border-color 0.15s;
      }
      .upload-dropzone:hover {
        border-color: #3b82f6;
      }
      .file-input-hidden {
        display: none;
      }
      .dropzone-label {
        cursor: pointer;
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 0.35rem;
      }
      .upload-icon {
        font-size: 1.75rem;
      }
      .upload-prompt {
        font-size: 0.875rem;
        color: #334155;
      }
      .upload-hint {
        font-size: 0.75rem;
        color: #94a3b8;
      }

      .url-image-adder {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
        margin-bottom: 1.25rem;
      }
      @media (max-width: 640px) {
        .form-card {
          padding: 1rem;
        }
        .page-title {
          font-size: 1.4rem;
        }
      }

      .image-previews-grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(80px, 1fr));
        gap: 0.75rem;
      }
      .preview-tile {
        position: relative;
        aspect-ratio: 1;
        border-radius: 0.375rem;
        border: 1px solid #e2e8f0;
        overflow: hidden;
        background: #f1f5f9;
      }
      .preview-tile img {
        width: 100%;
        height: 100%;
        object-fit: cover;
      }
      .preview-tile.is-primary {
        border: 2px solid #3b82f6;
      }
      .preview-tile.is-broken {
        border: 2px dashed #ef4444;
        background: #fef2f2;
      }
      .broken-preview-box {
        width: 100%;
        height: 100%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 11px;
        font-weight: 700;
        color: #b91c1c;
        text-align: center;
        padding: 4px;
      }
      .remove-img-btn {
        position: absolute;
        top: 2px;
        right: 2px;
        width: 18px;
        height: 18px;
        background: rgba(0, 0, 0, 0.6);
        color: #ffffff;
        border: none;
        border-radius: 50%;
        cursor: pointer;
        font-size: 10px;
        display: flex;
        align-items: center;
        justify-content: center;
      }
      .primary-badge {
        position: absolute;
        bottom: 2px;
        left: 2px;
        background: #3b82f6;
        color: #ffffff;
        font-size: 8px;
        font-weight: 700;
        padding: 1px 3px;
        border-radius: 2px;
        text-transform: uppercase;
      }
      .set-cover-btn {
        position: absolute;
        bottom: 2px;
        left: 2px;
        background: rgba(15, 23, 42, 0.78);
        color: #ffffff;
        border: none;
        font-size: 8px;
        font-weight: 700;
        padding: 2px 4px;
        border-radius: 2px;
        cursor: pointer;
      }

      .checkbox-group {
        margin-bottom: 1rem;
      }
      .switch-label {
        display: flex;
        align-items: center;
        gap: 0.6rem;
        font-size: 0.875rem;
        cursor: pointer;
        user-select: none;
      }
      .switch-label input[type="checkbox"] {
        width: 16px;
        height: 16px;
      }
      .ai-copy-box {
        margin-top: 1rem;
        padding: 0.9rem 1rem;
        border: 1px solid #bfdbfe;
        background: #f8fbff;
        border-radius: 0.5rem;
      }
      .ai-copy-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.65rem;
        margin-bottom: 0.65rem;
      }
      .ai-copy-sub {
        display: block;
        font-size: 0.75rem;
        color: #64748b;
      }
      .ai-copy-controls {
        display: flex;
        gap: 0.45rem;
        align-items: center;
        flex-wrap: wrap;
      }
      .ai-tone-select {
        width: auto;
        min-width: 130px;
        padding: 0.35rem 0.5rem;
        font-size: 0.8rem;
      }
      .ai-copy-inputs {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
        gap: 0.5rem;
      }
      .ai-draft-preview {
        margin-top: 0.85rem;
        background: #ffffff;
        border: 1px solid #dbeafe;
        border-radius: 0.45rem;
        padding: 0.85rem;
        font-size: 0.84rem;
      }
      .ai-draft-meta {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.45rem;
        font-size: 0.72rem;
        color: #64748b;
        margin-bottom: 0.5rem;
      }
      .ai-draft-pill {
        background: #eff6ff;
        color: #1d4ed8;
        font-weight: 700;
        padding: 0.1rem 0.45rem;
        border-radius: 9999px;
      }
      .ai-draft-pill.demo {
        background: #e0f2fe;
        color: #075985;
      }
      .ai-draft-headline { margin: 0 0 0.25rem; }
      .ai-draft-desc { margin: 0 0 0.5rem; color: #334155; }
      .ai-draft-bullets { margin: 0 0 0.5rem; padding-left: 1.2rem; color: #334155; }
      .ai-seo-preview {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 0.35rem;
        padding: 0.5rem 0.65rem;
        font-size: 0.78rem;
        color: #475569;
        margin-bottom: 0.65rem;
      }
      .ai-draft-actions { display: flex; gap: 0.5rem; flex-wrap: wrap; }
    `,
  ],
})
export class StoreAdminProductFormComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly fb = inject(FormBuilder);
  private readonly catalogService = inject(CatalogService);
  private readonly commerceService = inject(CommerceAdminService);
  private readonly aiService = inject(AIService);
  readonly tenantContext = inject(TenantContextService);

  storeSlug = "";
  productId: string | null = null;
  readonly isEditMode = signal<boolean>(false);
  readonly isSubmitting = signal<boolean>(false);
  readonly errorMessage = signal<string | null>(null);
  readonly categories = signal<Category[]>([]);
  readonly suppliers = signal<Supplier[]>([]);
  readonly imageUrls = signal<string[]>([]);
  readonly isUploadingMedia = signal<boolean>(false);
  readonly uploadError = signal<string | null>(null);
  readonly brokenImageUrls = signal<Record<string, boolean>>({});
  readonly aiDraft = signal<ProductCopyResponse | null>(null);
  readonly aiDraftLoading = signal<boolean>(false);
  readonly aiDraftError = signal<string | null>(null);
  aiTone: ProductCopyTone = "professional";
  aiKeyFeatures = "";
  aiAudience = "";

  readonly isDropshippingEnabled = computed(() => {
    const t = this.tenantContext.currentTenant();
    return Boolean(t?.dropshippingEnabled ?? t?.dropshipping_enabled ?? false);
  });

  manualImageUrl = "";

  form: FormGroup = this.fb.group({
    name: ["", [Validators.required, Validators.minLength(2)]],
    slug: ["", [Validators.required, Validators.pattern(/^[a-z0-9-]+$/)]],
    description: [""],
    basePrice: [0, [Validators.required, Validators.min(0)]],
    compareAtPrice: [null],
    costPrice: [null, [Validators.min(0)]],
    currency: [this.tenantContext.currencyCode()],
    categoryId: [null],
    fulfillmentType: ["in_house"],
    supplierId: [null],
    isActive: [true],
    isFeatured: [false],
    variants: this.fb.array([]),
  });

  isDropshipMode(): boolean {
    return this.form.get("fulfillmentType")?.value === "dropship";
  }

  onFulfillmentChange(): void {
    if (this.isDropshipMode()) {
      for (const ctrl of this.variantsArray.controls) {
        if (!this.isEditMode()) {
          ctrl.patchValue({ trackInventory: false });
        }
      }
    } else {
      this.form.patchValue({ supplierId: null });
      for (const ctrl of this.variantsArray.controls) {
        ctrl.patchValue({ trackInventory: true });
      }
    }
  }

  private readonly _syncCurrencyEffect = effect(() => {
    const storeCurrency = this.tenantContext.currencyCode();
    const ctrl = this.form.get("currency");
    if (!this.isEditMode() && ctrl && !ctrl.dirty) {
      ctrl.setValue(storeCurrency, { emitEvent: false });
    }
  });

  get variantsArray(): FormArray {
    return this.form.get("variants") as FormArray;
  }

  ngOnInit(): void {
    this.storeSlug =
      this.route.snapshot.paramMap.get("storeSlug") ||
      this.route.parent?.snapshot.paramMap.get("storeSlug") ||
      "apex-athletics";

    this.productId = this.route.snapshot.paramMap.get("id");
    this.isEditMode.set(!!this.productId);

    this.loadCategories();
    if (this.isDropshippingEnabled()) {
      this.loadSuppliers();
    } else if (this.storeSlug) {
      this.tenantContext.loadCurrentTenant(this.storeSlug).subscribe({
        next: (t) => {
          if (t?.dropshippingEnabled || t?.dropshipping_enabled) {
            this.loadSuppliers();
          }
        },
      });
    }

    if (this.productId) {
      this.loadExistingProduct(this.productId);
    } else {
      this.form.patchValue({ currency: this.tenantContext.currencyCode() });
      // Default: 1 unique default variant row
      this.addVariantRow(this.generateDefaultSku(), "Standard", 0);
    }
  }

  loadCategories(): void {
    this.catalogService.adminGetCategories(this.storeSlug).subscribe({
      next: (cats) => this.categories.set(cats),
      error: (err) => console.error("Failed to load categories", err),
    });
  }

  loadSuppliers(): void {
    this.commerceService.listSuppliers(this.storeSlug, true).subscribe({
      next: (sups) => this.suppliers.set(sups),
      error: () => this.suppliers.set([]),
    });
  }

  loadExistingProduct(id: string): void {
    this.catalogService.adminGetProduct(this.storeSlug, id).subscribe({
      next: (product) => {
        this.form.patchValue({
          name: product.name,
          slug: product.slug,
          description: product.description,
          basePrice: product.basePrice ?? product.base_price,
          compareAtPrice: product.compareAtPrice ?? product.compare_at_price,
          costPrice: product.costPrice ?? product.cost_price ?? null,
          currency: product.currency,
          categoryId: product.categoryId ?? product.category_id,
          fulfillmentType:
            product.fulfillmentType ?? product.fulfillment_type ?? "in_house",
          supplierId: product.supplierId ?? product.supplier_id ?? null,
          isActive: product.isActive ?? product.is_active,
          isFeatured: product.isFeatured ?? product.is_featured,
        });

        if (product.images && product.images.length > 0) {
          this.imageUrls.set(product.images.map((img) => img.url));
        } else if (product.thumbnailUrl || product.thumbnail_url) {
          this.imageUrls.set([
            product.thumbnailUrl || product.thumbnail_url || "",
          ]);
        }

        this.variantsArray.clear();
        if (product.variants && product.variants.length > 0) {
          for (const v of product.variants) {
            this.addVariantRow(
              v.sku,
              v.name,
              v.inventoryQuantity ?? v.inventory_quantity ?? 0,
              v.price ?? null,
              v.costPrice ?? v.cost_price ?? null,
              v.id,
              v.trackInventory ?? v.track_inventory ?? true,
              v.supplierSku ?? v.supplier_sku ?? null,
              v.supplierShippingCost ?? v.supplier_shipping_cost ?? null,
              v.supplierProductUrl ?? v.supplier_product_url ?? null,
            );
          }
        } else {
          this.addVariantRow(this.generateDefaultSku(), "Standard", 0);
        }
      },
      error: (err) => {
        this.errorMessage.set(
          "Could not load existing product: " +
            (err.error?.detail || err.message),
        );
      },
    });
  }

  estimatedMarginPct(): number | null {
    const price = Number(this.form.get("basePrice")?.value || 0);
    const cost = Number(this.form.get("costPrice")?.value || 0);
    if (price <= 0 || cost <= 0) return null;
    return Math.round(((price - cost) / price) * 1000) / 10;
  }

  generateDefaultSku(): string {
    return "SKU-" + Math.random().toString(36).substring(2, 8).toUpperCase();
  }

  generateAIDraft(): void {
    const productName = (this.form.get("name")?.value || "").trim();
    if (!productName) return;

    const categoryId = this.form.get("categoryId")?.value;
    const categoryName =
      this.categories().find((c) => c.id === categoryId)?.name || undefined;
    const rawPrice = Number(this.form.get("basePrice")?.value);

    this.aiDraftLoading.set(true);
    this.aiDraftError.set(null);

    this.aiService
      .generateProductCopy(this.storeSlug, {
        name: productName,
        categoryName,
        basePrice: Number.isFinite(rawPrice) && rawPrice > 0 ? rawPrice : undefined,
        currency: this.form.get("currency")?.value || this.tenantContext.currencyCode(),
        existingDescription: this.form.get("description")?.value || undefined,
        keyFeatures: this.aiKeyFeatures.trim() || undefined,
        targetAudience: this.aiAudience.trim() || undefined,
        tone: this.aiTone,
      })
      .subscribe({
        next: (res) => {
          this.aiDraft.set(res);
          this.aiDraftLoading.set(false);
        },
        error: (err) => {
          this.aiDraftError.set(
            err?.error?.detail || "Could not generate AI draft. Check your AI plan and store toggle."
          );
          this.aiDraftLoading.set(false);
        },
      });
  }

  applyAIDraft(): void {
    const d = this.aiDraft();
    if (!d) return;
    const bullets =
      d.draft.bulletHighlights.length > 0
        ? "\n\nHighlights:\n" + d.draft.bulletHighlights.map((b) => `- ${b}`).join("\n")
        : "";
    this.form.patchValue({
      description: `${d.draft.description}${bullets}`,
    });
    this.form.get("description")?.markAsDirty();
    this.aiDraft.set(null);
  }

  addVariantRow(
    sku = "",
    name = "",
    qty = 0,
    price: number | null = null,
    costPrice: number | null = null,
    id: string | null = null,
    trackInventory = true,
    supplierSku: string | null = null,
    supplierShippingCost: number | null = null,
    supplierProductUrl: string | null = null,
  ): void {
    const group = this.fb.group({
      id: [id],
      sku: [sku, Validators.required],
      name: [name, Validators.required],
      price: [price],
      costPrice: [costPrice],
      inventoryQuantity: [qty, [Validators.required, Validators.min(0)]],
      trackInventory: [
        this.isDropshipMode() && id === null ? false : trackInventory,
      ],
      supplierSku: [supplierSku],
      supplierShippingCost: [supplierShippingCost],
      supplierProductUrl: [supplierProductUrl],
    });
    this.variantsArray.push(group);
  }

  removeVariantRow(index: number): void {
    if (this.variantsArray.length > 1) {
      this.variantsArray.removeAt(index);
    }
  }

  onNameChange(): void {
    if (!this.isEditMode()) {
      const name = this.form.get("name")?.value || "";
      const slug = name
        .toLowerCase()
        .trim()
        .replace(/[^a-z0-9\s-]/g, "")
        .replace(/\s+/g, "-");
      this.form.patchValue({ slug });
    }
  }

  onFileSelected(event: any): void {
    const input = event.target as HTMLInputElement | null;
    const file = input?.files?.[0];
    if (input) {
      input.value = "";
    }
    if (!file) return;

    this.isUploadingMedia.set(true);
    this.uploadError.set(null);
    this.catalogService.adminUploadMedia(this.storeSlug, file).subscribe({
      next: (res) => {
        this.isUploadingMedia.set(false);
        this.imageUrls.update((imgs) => {
          // Put freshly uploaded image first if previous cover image is broken
          if (imgs.length > 0 && this.brokenImageUrls()[imgs[0]]) {
            return [res.url, ...imgs];
          }
          return [...imgs, res.url];
        });
      },
      error: (err) => {
        this.isUploadingMedia.set(false);
        this.uploadError.set(
          "Image upload failed: " + (err.error?.detail || err.message),
        );
      },
    });
  }

  addManualImage(): void {
    if (this.manualImageUrl.trim()) {
      this.uploadError.set(null);
      this.imageUrls.update((imgs) => [...imgs, this.manualImageUrl.trim()]);
      this.manualImageUrl = "";
    }
  }

  removeImage(index: number): void {
    this.imageUrls.update((imgs) => imgs.filter((_, i) => i !== index));
  }

  setAsCover(index: number): void {
    this.imageUrls.update((imgs) => {
      if (index <= 0 || index >= imgs.length) return imgs;
      const chosen = imgs[index];
      return [chosen, ...imgs.filter((_, i) => i !== index)];
    });
  }

  markPreviewBroken(url: string): void {
    this.brokenImageUrls.update((prev) => ({ ...prev, [url]: true }));
  }

  onSubmit(): void {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    this.isSubmitting.set(true);
    this.errorMessage.set(null);

    const fv = this.form.value;

    if (this.isEditMode() && this.productId) {
      const updateData: ProductUpdateRequest = {
        name: fv.name,
        slug: fv.slug,
        description: fv.description,
        basePrice: fv.basePrice,
        compareAtPrice: fv.compareAtPrice,
        costPrice: fv.costPrice,
        currency: fv.currency,
        categoryId: fv.categoryId,
        fulfillmentType: fv.fulfillmentType || "in_house",
        supplierId:
          fv.fulfillmentType === "dropship" ? fv.supplierId || null : null,
        isActive: fv.isActive,
        isFeatured: fv.isFeatured,
        variants: fv.variants.map((v: any) => ({
          id: v.id || undefined,
          sku: v.sku,
          name: v.name,
          price: v.price && Number(v.price) > 0 ? Number(v.price) : null,
          costPrice:
            v.costPrice !== null && v.costPrice !== ""
              ? Number(v.costPrice)
              : null,
          inventoryQuantity: Number(v.inventoryQuantity || 0),
          trackInventory: v.trackInventory !== false,
          supplierSku: v.supplierSku?.trim() || null,
          supplierShippingCost:
            v.supplierShippingCost !== null && v.supplierShippingCost !== ""
              ? Number(v.supplierShippingCost)
              : null,
          supplierProductUrl: v.supplierProductUrl?.trim() || null,
        })),
        images: this.imageUrls().map((url, idx) => ({
          url,
          sortOrder: idx,
          isThumbnail: idx === 0,
        })),
      };

      this.catalogService
        .adminUpdateProduct(this.storeSlug, this.productId, updateData)
        .subscribe({
          next: () => {
            this.router.navigate(["/admin", this.storeSlug, "products"]);
          },
          error: (err) => {
            this.errorMessage.set(
              "Update failed: " + (err.error?.detail || err.message),
            );
            this.isSubmitting.set(false);
          },
        });
    } else {
      const createData: ProductCreateRequest = {
        name: fv.name,
        slug: fv.slug,
        description: fv.description,
        basePrice: fv.basePrice,
        compareAtPrice: fv.compareAtPrice,
        costPrice: fv.costPrice,
        currency: fv.currency,
        categoryId: fv.categoryId,
        fulfillmentType: fv.fulfillmentType || "in_house",
        supplierId:
          fv.fulfillmentType === "dropship" ? fv.supplierId || null : null,
        isActive: fv.isActive,
        isFeatured: fv.isFeatured,
        variants: fv.variants.map((v: any) => ({
          sku: v.sku,
          name: v.name,
          price: v.price && Number(v.price) > 0 ? Number(v.price) : null,
          costPrice:
            v.costPrice !== null && v.costPrice !== ""
              ? Number(v.costPrice)
              : null,
          inventoryQuantity: Number(v.inventoryQuantity || 0),
          trackInventory: v.trackInventory !== false,
          supplierSku: v.supplierSku?.trim() || null,
          supplierShippingCost:
            v.supplierShippingCost !== null && v.supplierShippingCost !== ""
              ? Number(v.supplierShippingCost)
              : null,
          supplierProductUrl: v.supplierProductUrl?.trim() || null,
        })),
        images: this.imageUrls().map((url, idx) => ({
          url,
          sortOrder: idx,
          isThumbnail: idx === 0,
        })),
      };

      this.catalogService
        .adminCreateProduct(this.storeSlug, createData)
        .subscribe({
          next: () => {
            this.router.navigate(["/admin", this.storeSlug, "products"]);
          },
          error: (err) => {
            this.errorMessage.set(
              "Create failed: " + (err.error?.detail || err.message),
            );
            this.isSubmitting.set(false);
          },
        });
    }
  }
}
