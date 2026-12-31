import {
  Component,
  ElementRef,
  HostListener,
  OnDestroy,
  effect,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { AIService } from '../../core/services/ai.service';
import { TenantContextService } from '../../core/services/tenant-context.service';
import { AssistantProductCard } from '../../core/models/ai.models';
import { MediaUrlPipe } from '../../shared/pipes/media-url.pipe';
import { StoreCurrencyPipe } from '../../shared/pipes/store-currency.pipe';

interface TextSegment {
  text: string;
  bold: boolean;
}

interface FormattedLine {
  isBullet: boolean;
  segments: TextSegment[];
}

interface ChatBubble {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  lines: FormattedLine[];
  recommendedProducts: AssistantProductCard[];
  toolsUsed: string[];
  provider?: string | null;
  timestamp: string;
}

interface IntentCard {
  icon: string;
  title: string;
  sub: string;
  prompt: string;
}

@Component({
  selector: 'app-shopping-assistant-widget',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, MediaUrlPipe, StoreCurrencyPipe],
  template: `
    @if (available() && activeSlug()) {
      <!-- Floating Launcher + Gentle Teaser -->
      @if (!isOpen()) {
        <div class="launcher-anchor">
          @if (showTeaser()) {
            <div class="teaser-bubble" (click)="openFromTeaser()">
              <span class="teaser-dot"></span>
              <span>Need help finding the right pick?</span>
              <button
                type="button"
                class="teaser-close"
                aria-label="Dismiss tip"
                (click)="dismissTeaser($event)"
              >
                ×
              </button>
            </div>
          }

          <button
            type="button"
            class="concierge-fab"
            (click)="toggleOpen()"
            aria-label="Open AI shopping concierge"
          >
            <span class="fab-ripple" aria-hidden="true"></span>
            <span class="fab-ripple r2" aria-hidden="true"></span>
            <span class="fab-ring">
              <span class="fab-halo" aria-hidden="true"></span>
              <span class="fab-core">
                <span class="fab-icon" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none">
                    <path
                      class="star-main"
                      d="M12 2.5C12.7 7.1 16.9 11.3 21.5 12C16.9 12.7 12.7 16.9 12 21.5C11.3 16.9 7.1 12.7 2.5 12C7.1 11.3 11.3 7.1 12 2.5Z"
                      fill="currentColor"
                    />
                    <circle class="star-s1" cx="19" cy="5" r="1.8" fill="#67e8f9" />
                    <circle class="star-s2" cx="5.5" cy="18.5" r="1.3" fill="#c4b5fd" />
                  </svg>
                </span>
                <span class="fab-label">Ask AI</span>
                <span class="live-dot" title="Live catalog connected"></span>
              </span>
            </span>
          </button>
        </div>
      }

      <!-- Mobile backdrop scrim -->
      @if (isOpen()) {
        <div class="panel-scrim" (click)="toggleOpen()" aria-hidden="true"></div>

        <section
          class="concierge-panel"
          [class.expanded]="isExpanded()"
          role="dialog"
          aria-modal="true"
          aria-label="AI Shopping Concierge"
        >
          <div class="sheet-handle" aria-hidden="true"></div>

          <!-- Aurora Glass Header -->
          <header class="panel-header">
            <div class="aurora-orb orb-a" aria-hidden="true"></div>
            <div class="aurora-orb orb-b" aria-hidden="true"></div>

            <div class="brand-cluster">
              <div class="header-avatar" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none">
                  <path
                    d="M12 3C12.6 7.2 16.8 11.4 21 12C16.8 12.6 12.6 16.8 12 21C11.4 16.8 7.2 12.6 3 12C7.2 11.4 11.4 7.2 12 3Z"
                    fill="url(#hdrSpark)"
                  />
                  <defs>
                    <linearGradient id="hdrSpark" x1="3" y1="3" x2="21" y2="21">
                      <stop stop-color="#93c5fd" />
                      <stop offset="1" stop-color="#67e8f9" />
                    </linearGradient>
                  </defs>
                </svg>
              </div>
              <div class="brand-copy">
                <div class="title-line">
                  <strong>{{ storeName() }}</strong>
                  <span class="concierge-badge">AI</span>
                </div>
                <span class="live-line">
                  <i class="live-dot sm"></i> Live catalog &amp; stock
                </span>
              </div>
            </div>

            <div class="header-actions">
              <button
                type="button"
                class="hdr-btn expand-btn"
                [title]="isExpanded() ? 'Compact view' : 'Expand view'"
                [attr.aria-label]="isExpanded() ? 'Compact view' : 'Expand view'"
                (click)="toggleExpand()"
              >
                @if (isExpanded()) {
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M4 14h6v6M20 10h-6V4M14 10l7-7M10 14l-7 7" />
                  </svg>
                } @else {
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7" />
                  </svg>
                }
              </button>
              <button
                type="button"
                class="hdr-btn"
                title="Start new conversation"
                aria-label="Start new conversation"
                (click)="resetChat()"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5" />
                </svg>
              </button>
              <button
                type="button"
                class="hdr-btn"
                title="Close (Esc)"
                aria-label="Close assistant"
                (click)="toggleOpen()"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round">
                  <path d="M18 6L6 18M6 6l12 12" />
                </svg>
              </button>
            </div>
          </header>

          <!-- Conversation Stream -->
          <div class="messages-area" #scrollArea aria-live="polite">
            @if (messages().length === 0) {
              <div class="welcome-stage">
                <div class="welcome-emblem" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none">
                    <path
                      d="M12 2C12.8 7.2 16.8 11.2 22 12C16.8 12.8 12.8 16.8 12 22C11.2 16.8 7.2 12.8 2 12C7.2 11.2 11.2 7.2 12 2Z"
                      fill="url(#welSpark)"
                    />
                    <defs>
                      <linearGradient id="welSpark" x1="2" y1="2" x2="22" y2="22">
                        <stop stop-color="#2563eb" />
                        <stop offset="0.5" stop-color="#4f46e5" />
                        <stop offset="1" stop-color="#06b6d4" />
                      </linearGradient>
                    </defs>
                  </svg>
                </div>
                <h3 class="welcome-title">Your Personal Shopper</h3>
                <p class="welcome-sub">{{ greeting() }}</p>

                <div class="intent-grid">
                  @for (card of intentCards; track card.title) {
                    <button
                      type="button"
                      class="intent-card"
                      (click)="sendQuickPrompt(card.prompt)"
                    >
                      <span class="intent-icon">{{ card.icon }}</span>
                      <span class="intent-title">{{ card.title }}</span>
                      <span class="intent-sub">{{ card.sub }}</span>
                    </button>
                  }
                </div>
              </div>
            }

            @for (m of messages(); track m.id; let isLast = $last) {
              <div class="msg-row" [class.user]="m.role === 'user'">
                @if (m.role === 'assistant') {
                  <div class="msg-avatar" aria-hidden="true">✦</div>
                }

                <div class="msg-col">
                  <div class="bubble">
                    @for (line of m.lines; track $index) {
                      <p class="b-line" [class.bullet]="line.isBullet">
                        @if (line.isBullet) {
                          <span class="b-dot" aria-hidden="true"></span>
                        }
                        <span>
                          @for (seg of line.segments; track $index) {
                            @if (seg.bold) {
                              <strong>{{ seg.text }}</strong>
                            } @else {
                              {{ seg.text }}
                            }
                          }
                        </span>
                      </p>
                    }

                    @if (m.role === 'assistant') {
                      <button
                        type="button"
                        class="copy-btn"
                        [title]="copiedId() === m.id ? 'Copied!' : 'Copy reply'"
                        (click)="copyReply(m)"
                      >
                        {{ copiedId() === m.id ? '✓' : '⧉' }}
                      </button>
                    }
                  </div>

                  @if (m.role === 'assistant' && (m.toolsUsed.length > 0 || m.provider === 'mock')) {
                    <div class="source-chips">
                      @for (t of m.toolsUsed; track t) {
                        <span class="src-chip">✓ {{ formatToolLabel(t) }}</span>
                      }
                      @if (m.provider === 'mock') {
                        <span class="src-chip demo">Demo Mode</span>
                      }
                      <span class="time-stamp">{{ m.timestamp }}</span>
                    </div>
                  } @else {
                    <span class="time-stamp alone">{{ m.timestamp }}</span>
                  }

                  <!-- Shoppable Lookbook Product Cards -->
                  @if (m.recommendedProducts.length > 0) {
                    <div
                      class="rec-rail"
                      [class.carousel]="m.recommendedProducts.length > 1"
                    >
                      @for (prod of m.recommendedProducts; track prod.slug) {
                        <a
                          [routerLink]="['/products', prod.slug]"
                          [queryParams]="{ store: activeSlug() }"
                          class="look-card"
                          (click)="isOpen.set(false)"
                        >
                          <div class="look-media">
                            @if (prod.thumbnailUrl && !brokenThumbs()[prod.slug]) {
                              <img
                                [src]="prod.thumbnailUrl | mediaUrl"
                                [alt]="prod.name"
                                loading="lazy"
                                (error)="markThumbBroken(prod.slug)"
                              />
                            } @else {
                              <div class="look-fallback">🛍️</div>
                            }
                            @if (prod.categoryName) {
                              <span class="look-cat">{{ prod.categoryName }}</span>
                            }
                            <span
                              class="look-stock"
                              [attr.data-status]="prod.stockStatus"
                            >
                              {{ formatStock(prod.stockStatus) }}
                            </span>
                          </div>
                          <div class="look-body">
                            <span class="look-name">{{ prod.name }}</span>
                            <div class="look-foot">
                              <strong class="look-price">
                                {{ prod.basePrice | storeCurrency: prod.currency }}
                              </strong>
                              <span class="look-cta">View →</span>
                            </div>
                          </div>
                        </a>
                      }
                    </div>
                  }

                  @if (m.role === 'assistant' && isLast && !isSending()) {
                    <div class="follow-strip">
                      @for (fp of followUps; track fp) {
                        <button type="button" class="follow-chip" (click)="sendQuickPrompt(fp)">
                          {{ fp }}
                        </button>
                      }
                    </div>
                  }
                </div>
              </div>
            }

            @if (isSending()) {
              <div class="msg-row">
                <div class="msg-avatar pulse" aria-hidden="true">✦</div>
                <div class="thinking-card">
                  <span class="thinking-label">{{ thinkingLabel() }}</span>
                  <div class="shimmer-line w-full"></div>
                  <div class="shimmer-line w-mid"></div>
                </div>
              </div>
            }

            @if (errorMsg()) {
              <div class="err-banner">
                <span>{{ errorMsg() }}</span>
              </div>
            }
          </div>

          <!-- Glass Pill Composer -->
          <footer class="composer-shell">
            <form class="composer-pill" (ngSubmit)="sendMessage()">
              <input
                type="text"
                class="composer-input"
                [(ngModel)]="draftMessage"
                name="draftMessage"
                maxlength="600"
                autocomplete="off"
                placeholder="Ask for products, gifts, or stock..."
                [disabled]="isSending()"
              />
              @if (draftMessage.length > 480) {
                <span class="char-cap">{{ draftMessage.length }}/600</span>
              }
              <button
                type="submit"
                class="send-circle"
                aria-label="Send message"
                [disabled]="isSending() || !draftMessage.trim()"
              >
                <svg viewBox="0 0 24 24" fill="none">
                  <path
                    d="M5 12H19M19 12L13 6M19 12L13 18"
                    stroke="currentColor"
                    stroke-width="2.2"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
            </form>
            <div class="trust-foot">
              Verified live store catalog · Powered by <strong>DhanDesk AI</strong>
            </div>
          </footer>
        </section>
      }
    }
  `,
  styles: [`
    .launcher-anchor{position:fixed;right:1.25rem;bottom:1.25rem;z-index:60;display:flex;flex-direction:column;align-items:flex-end;gap:.65rem}
    .teaser-bubble{display:inline-flex;align-items:center;gap:.5rem;background:#fff;color:#0f172a;border:1px solid #e2e8f0;border-radius:999px;padding:.5rem .65rem .5rem .85rem;font-size:.78rem;font-weight:600;box-shadow:0 12px 30px #0f172a24;cursor:pointer;animation:floatIn .4s cubic-bezier(.16,1,.3,1)}
    .teaser-dot{width:7px;height:7px;border-radius:50%;background:#2563eb;box-shadow:0 0 0 4px #2563eb2e}
    .teaser-close{border:none;background:#f1f5f9;color:#64748b;width:20px;height:20px;border-radius:50%;font-size:.85rem;line-height:1}
    .concierge-fab{position:relative;border:none;background:none;padding:0;border-radius:999px;overflow:visible;animation:fabBob 3.2s ease-in-out infinite;transition:transform .22s cubic-bezier(.16,1,.3,1)}
    .concierge-fab:hover{animation-play-state:paused;transform:translateY(-4px) scale(1.05)}
    .fab-ripple{position:absolute;inset:-4px;border-radius:999px;background:linear-gradient(120deg,#3b82f6,#6366f1,#06b6d4);opacity:0;pointer-events:none;animation:rippleOut 2.8s ease-out infinite}
    .fab-ripple.r2{animation-delay:1.4s}
    .fab-ring{position:relative;display:block;padding:2.5px;border-radius:999px;overflow:hidden;box-shadow:0 14px 34px #2563eb66,0 4px 12px #0f172a47}
    .fab-halo{position:absolute;inset:-70%;background:conic-gradient(from 0deg,#38bdf8,#3b82f6,#8b5cf6,#ec4899,#06b6d4,#38bdf8);animation:spinHalo 3s linear infinite}
    .concierge-fab:hover .fab-halo{animation-duration:1.4s}
    .fab-core{position:relative;z-index:1;display:inline-flex;align-items:center;gap:.55rem;background:linear-gradient(135deg,#0b1220,#1e293b);color:#f8fafc;border-radius:999px;padding:.76rem 1.28rem;font-size:.92rem;font-weight:700;letter-spacing:.01em;overflow:hidden}
    .fab-core::after{content:'';position:absolute;inset:0;background:linear-gradient(110deg,transparent 25%,#ffffff45 50%,transparent 75%);transform:translateX(-120%);animation:sheen 3.6s ease-in-out infinite;pointer-events:none}
    .fab-icon{width:20px;height:20px;display:inline-flex;color:#93c5fd;transition:transform .35s}
    .concierge-fab:hover .fab-icon{transform:rotate(28deg) scale(1.14)}
    .star-main{transform-origin:center;animation:starBeat 2.6s ease-in-out infinite}
    .star-s1{animation:twinkle 1.8s ease-in-out infinite}
    .star-s2{animation:twinkle 1.8s ease-in-out .9s infinite}
    .fab-label{background:linear-gradient(90deg,#f8fafc,#bae6fd,#f8fafc);background-size:200% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:labelGlow 4s linear infinite}
    .live-dot{width:8px;height:8px;border-radius:50%;background:#22c55e;animation:livePulse 2.2s infinite;display:inline-block}
    .live-dot.sm{width:6px;height:6px}
    .panel-scrim,.sheet-handle{display:none}
    .concierge-panel{position:fixed;right:1.25rem;bottom:1.25rem;width:min(420px,calc(100vw - 1.5rem));height:min(620px,calc(100vh - 2.5rem));background:#fff;border:1px solid #cbd5e1e6;border-radius:1.4rem;box-shadow:0 28px 64px #0f172a3d,0 0 0 1px #ffffffa6 inset;z-index:65;display:flex;flex-direction:column;overflow:hidden;animation:panelIn .28s cubic-bezier(.16,1,.3,1);transition:width .25s}
    .concierge-panel.expanded{width:min(560px,calc(100vw - 2rem))}
    .panel-header{position:relative;overflow:hidden;background:#0b1220;color:#f8fafc;padding:.95rem 1rem;display:flex;justify-content:space-between;align-items:center;gap:.75rem;flex-shrink:0}
    .aurora-orb{position:absolute;border-radius:50%;filter:blur(26px);opacity:.55;pointer-events:none}
    .orb-a{width:130px;height:130px;background:#2563eb;top:-60px;left:-30px;animation:drift 9s ease-in-out infinite alternate}
    .orb-b{width:120px;height:120px;background:#06b6d4;bottom:-70px;right:10px;animation:drift 11s ease-in-out infinite alternate-reverse}
    .brand-cluster{position:relative;z-index:1;display:flex;align-items:center;gap:.65rem;min-width:0}
    .header-avatar{width:38px;height:38px;border-radius:12px;background:#ffffff1a;border:1px solid #ffffff2e;backdrop-filter:blur(8px);display:flex;align-items:center;justify-content:center;flex-shrink:0}
    .header-avatar svg{width:22px;height:22px}
    .brand-copy{min-width:0}
    .title-line{display:flex;align-items:center;gap:.4rem}
    .title-line strong{font-size:.92rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .concierge-badge{background:linear-gradient(135deg,#3b82f6,#06b6d4);color:#fff;font-size:.62rem;font-weight:800;padding:.1rem .4rem;border-radius:999px;letter-spacing:.04em}
    .live-line{display:inline-flex;align-items:center;gap:.35rem;font-size:.7rem;color:#cbd5e1}
    .header-actions{position:relative;z-index:1;display:flex;gap:.3rem;flex-shrink:0}
    .hdr-btn{width:30px;height:30px;border-radius:9px;border:1px solid #ffffff24;background:#ffffff1a;color:#f8fafc;display:inline-flex;align-items:center;justify-content:center;transition:background .15s,transform .15s}
    .hdr-btn svg{width:15px;height:15px}
    .hdr-btn:hover{background:#ffffff38;transform:scale(1.06)}
    .messages-area{flex:1;overflow-y:auto;padding:1rem .9rem;background:radial-gradient(circle at top right,#eff6ff,#f8fafc 42%,#f1f5f9);display:flex;flex-direction:column;gap:.85rem;scroll-behavior:smooth}
    .welcome-stage{text-align:center;padding:1rem .25rem .5rem;animation:floatIn .35s}
    .welcome-emblem{width:54px;height:54px;margin:0 auto .75rem;border-radius:18px;background:#fff;border:1px solid #dbeafe;box-shadow:0 10px 26px #2563eb29;display:flex;align-items:center;justify-content:center}
    .welcome-emblem svg{width:30px;height:30px}
    .welcome-title{font-size:1.05rem;font-weight:800;color:#0f172a;margin-bottom:.3rem}
    .welcome-sub{font-size:.8rem;color:#64748b;line-height:1.45;margin-bottom:1rem;padding:0 .4rem}
    .intent-grid{display:grid;grid-template-columns:1fr 1fr;gap:.55rem;text-align:left}
    .intent-card{background:#fff;border:1px solid #e2e8f0;border-radius:.9rem;padding:.7rem .75rem;display:flex;flex-direction:column;gap:.15rem;box-shadow:0 2px 6px #0f172a0a;transition:transform .15s,border-color .15s,box-shadow .15s}
    .intent-card:hover{transform:translateY(-2px);border-color:#93c5fd;box-shadow:0 8px 18px #2563eb1a}
    .intent-icon{font-size:1.1rem;margin-bottom:.15rem}
    .intent-title{font-size:.78rem;font-weight:700;color:#0f172a}
    .intent-sub{font-size:.69rem;color:#64748b}
    .msg-row{display:flex;align-items:flex-start;gap:.5rem;animation:floatIn .25s}
    .msg-row.user{justify-content:flex-end}
    .msg-avatar{width:26px;height:26px;border-radius:9px;background:linear-gradient(135deg,#2563eb,#06b6d4);color:#fff;font-size:.78rem;display:flex;align-items:center;justify-content:center;flex-shrink:0;margin-top:2px;box-shadow:0 4px 10px #2563eb40}
    .msg-avatar.pulse{animation:softScale 1.2s ease-in-out infinite}
    .msg-col{max-width:86%;min-width:0;display:flex;flex-direction:column;gap:.28rem}
    .msg-row.user .msg-col{align-items:flex-end}
    .bubble{position:relative;background:#fff;border:1px solid #e2e8f0;border-radius:6px 18px 18px;padding:.68rem .88rem;font-size:.84rem;color:#0f172a;box-shadow:0 3px 10px #0f172a0d}
    .msg-row.user .bubble{background:linear-gradient(135deg,#2563eb,#4f46e5);color:#fff;border:none;border-radius:18px 18px 4px;box-shadow:0 6px 16px #2563eb40}
    .b-line{margin:0;line-height:1.48}
    .b-line+.b-line{margin-top:.32rem}
    .b-line.bullet{display:flex;align-items:flex-start;gap:.42rem;padding-left:.1rem}
    .b-dot{width:5px;height:5px;border-radius:50%;background:#2563eb;margin-top:.46rem;flex-shrink:0}
    .copy-btn{position:absolute;top:6px;right:6px;opacity:0;width:22px;height:22px;border:1px solid #e2e8f0;border-radius:6px;background:#f8fafc;color:#475569;font-size:.7rem;transition:opacity .15s}
    .bubble:hover .copy-btn{opacity:1}
    .source-chips{display:flex;flex-wrap:wrap;align-items:center;gap:.3rem;padding-left:.15rem}
    .src-chip{font-size:.63rem;font-weight:700;color:#166534;background:#dcfce7;padding:.1rem .42rem;border-radius:999px}
    .src-chip.demo{color:#075985;background:#e0f2fe}
    .time-stamp{font-size:.62rem;color:#94a3b8}
    .time-stamp.alone{padding:0 .2rem}
    .rec-rail{display:flex;flex-direction:column;gap:.5rem;margin-top:.25rem;width:100%}
    .rec-rail.carousel{flex-direction:row;overflow-x:auto;scroll-snap-type:x mandatory;padding-bottom:.35rem;scrollbar-width:thin}
    .look-card{display:flex;flex-direction:column;background:#fff;border:1px solid #e2e8f0;border-radius:.9rem;overflow:hidden;text-decoration:none;color:#0f172a;box-shadow:0 4px 12px #0f172a0f;transition:transform .15s,border-color .15s;flex:0 0 185px;scroll-snap-align:start}
    .rec-rail:not(.carousel) .look-card{flex:1 1 auto}
    .look-card:hover{transform:translateY(-2px);border-color:#60a5fa;text-decoration:none}
    .look-media{position:relative;aspect-ratio:16/10;background:#e2e8f0;overflow:hidden}
    .look-media img{width:100%;height:100%;object-fit:cover;display:block}
    .look-fallback{width:100%;height:100%;display:flex;align-items:center;justify-content:center;font-size:1.5rem;background:linear-gradient(135deg,#eff6ff,#e0e7ff)}
    .look-cat{position:absolute;top:6px;left:6px;background:#0f172ab8;color:#f8fafc;backdrop-filter:blur(4px);font-size:.6rem;font-weight:700;padding:.12rem .4rem;border-radius:999px}
    .look-stock{position:absolute;bottom:6px;right:6px;font-size:.6rem;font-weight:700;padding:.12rem .42rem;border-radius:999px;background:#dcfce7;color:#166534}
    .look-stock[data-status='low_stock']{background:#fef3c7;color:#92400e}
    .look-stock[data-status='out_of_stock']{background:#fee2e2;color:#991b1b}
    .look-body{padding:.55rem .65rem;display:flex;flex-direction:column;gap:.3rem}
    .look-name{font-size:.77rem;font-weight:700;line-height:1.25;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
    .look-foot{display:flex;justify-content:space-between;align-items:center}
    .look-price{font-size:.8rem;color:#0f172a}
    .look-cta{font-size:.68rem;font-weight:700;color:#2563eb}
    .follow-strip{display:flex;flex-wrap:wrap;gap:.32rem;margin-top:.25rem}
    .follow-chip{background:#fff;border:1px solid #dbeafe;color:#1d4ed8;font-size:.69rem;font-weight:600;padding:.24rem .58rem;border-radius:999px}
    .follow-chip:hover{background:#eff6ff}
    .thinking-card{background:#fff;border:1px solid #e2e8f0;border-radius:6px 16px 16px;padding:.65rem .85rem;min-width:195px;display:flex;flex-direction:column;gap:.38rem}
    .thinking-label{font-size:.74rem;font-weight:600;color:#2563eb}
    .shimmer-line{height:7px;border-radius:999px;background:linear-gradient(90deg,#e2e8f0 25%,#eff6ff 50%,#e2e8f0 75%);background-size:200% 100%;animation:shimmer 1.2s infinite}
    .w-full{width:100%}.w-mid{width:68%}
    .err-banner{background:#fef2f2;color:#991b1b;border:1px solid #fecaca;border-radius:.75rem;padding:.55rem .75rem;font-size:.78rem}
    .composer-shell{padding:.7rem .8rem .55rem;background:#fff;border-top:1px solid #e2e8f0;flex-shrink:0}
    .composer-pill{display:flex;align-items:center;gap:.45rem;background:#f8fafc;border:1.5px solid #cbd5e1;border-radius:999px;padding:.3rem .35rem .3rem .9rem;transition:border-color .15s,box-shadow .15s}
    .composer-pill:focus-within{border-color:#2563eb;background:#fff;box-shadow:0 0 0 3px #2563eb24}
    .composer-input{flex:1;min-width:0;border:none;background:none;font-size:.84rem;color:#0f172a;outline:none}
    .char-cap{font-size:.65rem;color:#94a3b8}
    .send-circle{width:34px;height:34px;border-radius:50%;border:none;background:linear-gradient(135deg,#2563eb,#4f46e5);color:#fff;display:flex;align-items:center;justify-content:center;flex-shrink:0;transition:transform .15s,opacity .15s}
    .send-circle svg{width:17px;height:17px}
    .send-circle:hover:not(:disabled){transform:scale(1.06)}
    .send-circle:disabled{opacity:.4;cursor:not-allowed}
    .trust-foot{text-align:center;font-size:.63rem;color:#94a3b8;margin-top:.4rem}
    @keyframes spinHalo{to{transform:rotate(360deg)}}
    @keyframes fabBob{0%,100%{transform:translateY(0)}50%{transform:translateY(-5px)}}
    @keyframes rippleOut{0%{transform:scale(1);opacity:.5}100%{transform:scale(1.38,1.55);opacity:0}}
    @keyframes sheen{0%,55%{transform:translateX(-120%)}100%{transform:translateX(120%)}}
    @keyframes starBeat{0%,100%{transform:scale(1)}50%{transform:scale(1.14)}}
    @keyframes twinkle{0%,100%{opacity:.25}50%{opacity:1}}
    @keyframes labelGlow{to{background-position:-200% 0}}
    @keyframes livePulse{0%,100%{box-shadow:0 0 0 0 #22c55e99}50%{box-shadow:0 0 0 5px #22c55e00}}
    @keyframes drift{from{transform:translate(0,0)}to{transform:translate(22px,14px)}}
    @keyframes panelIn{from{opacity:0;transform:translateY(18px) scale(.95)}to{opacity:1;transform:none}}
    @keyframes floatIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
    @keyframes shimmer{from{background-position:200% 0}to{background-position:-200% 0}}
    @keyframes softScale{0%,100%{transform:scale(1)}50%{transform:scale(1.1)}}
    @media(max-width:640px){
      .launcher-anchor{right:.9rem;bottom:.9rem}
      .teaser-bubble,.expand-btn{display:none}
      .panel-scrim{display:block;position:fixed;inset:0;background:#0f172a73;backdrop-filter:blur(2px);z-index:64}
      .concierge-panel,.concierge-panel.expanded{left:0;right:0;bottom:0;width:100vw;height:84vh;border-radius:1.4rem 1.4rem 0 0}
      .sheet-handle{display:block;width:38px;height:4px;border-radius:999px;background:#ffffff59;position:absolute;top:6px;left:50%;transform:translateX(-50%);z-index:3}
    }
    @media(prefers-reduced-motion:reduce){*,::before,::after{animation:none!important;transition:none!important}}
  `],
})
export class ShoppingAssistantWidgetComponent implements OnDestroy {
  private readonly aiService = inject(AIService);
  private readonly tenantContext = inject(TenantContextService);
  private readonly scrollArea = viewChild<ElementRef<HTMLElement>>('scrollArea');

  readonly activeSlug = signal<string>('');
  readonly available = signal(false);
  readonly storeName = signal('');
  readonly greeting = signal('');
  readonly isOpen = signal(false);
  readonly isExpanded = signal(false);
  readonly isSending = signal(false);
  readonly showTeaser = signal(false);
  readonly errorMsg = signal<string | null>(null);
  readonly copiedId = signal<string | null>(null);
  readonly brokenThumbs = signal<Record<string, boolean>>({});
  readonly messages = signal<ChatBubble[]>([]);
  readonly thinkingLabel = signal('Scanning live catalog...');

  readonly intentCards: IntentCard[] = [
    { icon: '🔥', title: 'Discover', sub: 'Popular & featured picks', prompt: 'Show me your featured or top products.' },
    { icon: '✅', title: 'In Stock Now', sub: 'Ready to order today', prompt: 'What products are currently in stock?' },
    { icon: '🧭', title: 'Categories', sub: 'Explore the full lineup', prompt: 'What categories do you offer?' },
    { icon: '🎁', title: 'Help Me Pick', sub: 'Smart gift & match ideas', prompt: 'Help me pick a great gift from your store.' },
  ];

  readonly followUps = ['Show more options', 'Check stock details', 'Browse categories'];

  private readonly thinkingStages = [
    'Scanning live catalog...',
    'Matching style & intent...',
    'Verifying live stock...',
  ];

  draftMessage = '';
  private conversationId: string | null = null;
  private sessionToken: string | null = null;
  private lastSlug = '';
  private teaserTimer?: ReturnType<typeof setTimeout>;
  private thinkingTimer?: ReturnType<typeof setInterval>;

  constructor() {
    effect(
      () => {
        const tenant = this.tenantContext.currentTenant();
        if (!tenant) {
          this.lastSlug = '';
          this.activeSlug.set('');
          this.available.set(false);
          this.isOpen.set(false);
          this.showTeaser.set(false);
          return;
        }
        if (tenant.slug !== this.lastSlug) {
          this.lastSlug = tenant.slug;
          this.activeSlug.set(tenant.slug);
          this.restoreSessionMeta(tenant.slug);
          this.checkAvailability(tenant.slug);
        }
      },
      { allowSignalWrites: true }
    );
  }

  @HostListener('document:keydown.escape')
  onEscape(): void {
    if (this.isOpen()) {
      this.isOpen.set(false);
    }
  }

  ngOnDestroy(): void {
    clearTimeout(this.teaserTimer);
    clearInterval(this.thinkingTimer);
  }

  private storageKey(slug: string): string {
    return `dhandesk_ai_chat_${slug}`;
  }

  private teaserKey(slug: string): string {
    return `dhandesk_ai_teaser_${slug}`;
  }

  private restoreSessionMeta(slug: string): void {
    this.messages.set([]);
    this.errorMsg.set(null);
    this.brokenThumbs.set({});
    this.conversationId = null;
    this.sessionToken = null;
    try {
      const raw = sessionStorage.getItem(this.storageKey(slug));
      if (raw) {
        const parsed = JSON.parse(raw);
        this.conversationId = parsed?.conversationId || null;
        this.sessionToken = parsed?.sessionToken || null;
      }
    } catch {
      // Ignore private browsing restrictions
    }
  }

  private persistSessionMeta(slug: string): void {
    try {
      if (this.conversationId && this.sessionToken) {
        sessionStorage.setItem(
          this.storageKey(slug),
          JSON.stringify({ conversationId: this.conversationId, sessionToken: this.sessionToken })
        );
      } else {
        sessionStorage.removeItem(this.storageKey(slug));
      }
    } catch {
      // Ignore storage quota errors
    }
  }

  private checkAvailability(slug: string): void {
    clearTimeout(this.teaserTimer);
    this.showTeaser.set(false);
    this.aiService.getStorefrontAIStatus(slug).subscribe({
      next: (st) => {
        this.available.set(st.available);
        this.storeName.set(st.storeName);
        this.greeting.set(st.greeting);
        if (st.available && !this.isDismissed(slug)) {
          this.teaserTimer = setTimeout(() => {
            if (!this.isOpen() && this.available()) {
              this.showTeaser.set(true);
            }
          }, 2800);
        }
      },
      error: () => this.available.set(false),
    });
  }

  private isDismissed(slug: string): boolean {
    try {
      return sessionStorage.getItem(this.teaserKey(slug)) === '1';
    } catch {
      return false;
    }
  }

  dismissTeaser(event: Event): void {
    event.stopPropagation();
    this.showTeaser.set(false);
    try {
      if (this.activeSlug()) {
        sessionStorage.setItem(this.teaserKey(this.activeSlug()), '1');
      }
    } catch {
      // Ignore
    }
  }

  openFromTeaser(): void {
    this.showTeaser.set(false);
    this.toggleOpen();
  }

  toggleOpen(): void {
    const next = !this.isOpen();
    this.isOpen.set(next);
    if (next) {
      this.showTeaser.set(false);
      if (this.messages().length === 0 && this.conversationId && this.sessionToken) {
        this.aiService
          .getConversationHistory(this.activeSlug(), this.conversationId, this.sessionToken)
          .subscribe({
            next: (hist) => {
              this.messages.set(
                hist.messages.map((m) => ({
                  id: m.id,
                  role: m.role,
                  content: m.content,
                  lines: this.parseFormattedLines(m.content),
                  recommendedProducts: m.recommendedProducts || [],
                  toolsUsed: m.toolsUsed || [],
                  provider: m.provider,
                  timestamp: this.formatTime(m.createdAt),
                }))
              );
              this.scrollToBottom();
            },
            error: () => this.resetChat(),
          });
      } else {
        this.scrollToBottom();
      }
    }
  }

  toggleExpand(): void {
    this.isExpanded.update((v) => !v);
  }

  resetChat(): void {
    this.conversationId = null;
    this.sessionToken = null;
    this.messages.set([]);
    this.errorMsg.set(null);
    if (this.activeSlug()) {
      this.persistSessionMeta(this.activeSlug());
    }
  }

  sendQuickPrompt(prompt: string): void {
    this.draftMessage = prompt;
    this.sendMessage();
  }

  sendMessage(): void {
    const text = this.draftMessage.trim();
    const slug = this.activeSlug();
    if (!text || !slug || this.isSending()) return;

    this.draftMessage = '';
    this.errorMsg.set(null);
    this.isSending.set(true);
    this.startThinkingCycle();

    this.messages.update((prev) => [
      ...prev,
      {
        id: `u-${Date.now()}`,
        role: 'user',
        content: text,
        lines: this.parseFormattedLines(text),
        recommendedProducts: [],
        toolsUsed: [],
        timestamp: this.formatTime(),
      },
    ]);
    this.scrollToBottom();

    this.aiService
      .sendStorefrontChat(slug, text, this.conversationId, this.sessionToken)
      .subscribe({
        next: (res) => {
          this.stopThinkingCycle();
          this.conversationId = res.conversationId;
          if (res.sessionToken) {
            this.sessionToken = res.sessionToken;
          }
          this.persistSessionMeta(slug);
          this.messages.update((prev) => [
            ...prev,
            {
              id: `a-${Date.now()}`,
              role: 'assistant',
              content: res.reply,
              lines: this.parseFormattedLines(res.reply),
              recommendedProducts: res.recommendedProducts || [],
              toolsUsed: res.toolsUsed || [],
              provider: res.provider,
              timestamp: this.formatTime(),
            },
          ]);
          this.isSending.set(false);
          this.scrollToBottom();
        },
        error: (err) => {
          this.stopThinkingCycle();
          this.errorMsg.set(
            err?.error?.detail || 'Assistant is temporarily unavailable. Please try again.'
          );
          this.isSending.set(false);
          this.scrollToBottom();
        },
      });
  }

  copyReply(bubble: ChatBubble): void {
    navigator.clipboard?.writeText(bubble.content).then(() => {
      this.copiedId.set(bubble.id);
      setTimeout(() => {
        if (this.copiedId() === bubble.id) this.copiedId.set(null);
      }, 1600);
    });
  }

  markThumbBroken(slug: string): void {
    this.brokenThumbs.update((prev) => ({ ...prev, [slug]: true }));
  }

  formatStock(status: string): string {
    if (status === 'out_of_stock') return 'Out of stock';
    if (status === 'low_stock') return 'Low stock';
    if (status === 'available') return 'Available';
    return 'In stock';
  }

  formatToolLabel(toolName: string): string {
    if (toolName === 'search_products') return 'Hybrid Search';
    if (toolName === 'check_stock') return 'Live Stock';
    if (toolName === 'get_product_details') return 'Product Specs';
    if (toolName === 'get_store_info') return 'Store Info';
    return toolName;
  }

  private startThinkingCycle(): void {
    clearInterval(this.thinkingTimer);
    let idx = 0;
    this.thinkingLabel.set(this.thinkingStages[0]);
    this.thinkingTimer = setInterval(() => {
      idx = (idx + 1) % this.thinkingStages.length;
      this.thinkingLabel.set(this.thinkingStages[idx]);
    }, 1500);
  }

  private stopThinkingCycle(): void {
    clearInterval(this.thinkingTimer);
  }

  private scrollToBottom(): void {
    setTimeout(() => {
      const el = this.scrollArea()?.nativeElement;
      if (el) el.scrollTop = el.scrollHeight;
    }, 40);
  }

  private formatTime(iso?: string): string {
    const dt = iso ? new Date(iso) : new Date();
    return dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  /** Safe inline formatter (no innerHTML / zero XSS): parses bullet lists & **bold** spans. */
  private parseFormattedLines(raw: string): FormattedLine[] {
    const out: FormattedLine[] = [];
    for (const line of (raw || '').split('\n')) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      const isBullet = /^[-*•]\s+/.test(trimmed);
      const clean = isBullet ? trimmed.replace(/^[-*•]\s+/, '') : trimmed;
      const segments: TextSegment[] = [];
      const parts = clean.split(/(\*\*[^*]+\*\*)/g);
      for (const part of parts) {
        if (!part) continue;
        if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
          segments.push({ text: part.slice(2, -2), bold: true });
        } else {
          segments.push({ text: part, bold: false });
        }
      }
      out.push({ isBullet, segments: segments.length ? segments : [{ text: clean, bold: false }] });
    }
    return out;
  }
}
