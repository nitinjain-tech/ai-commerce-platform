import { HttpInterceptorFn, HttpRequest, HttpHandlerFn, HttpErrorResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';

export const errorInterceptor: HttpInterceptorFn = (req: HttpRequest<unknown>, next: HttpHandlerFn) => {
  const router = inject(Router);

  return next(req).pipe(
    catchError((error: HttpErrorResponse) => {
      if (error.status === 401 && !req.url.includes('/api/v1/auth/login')) {
        const currentUrl = router.url;
        router.navigate(['/login'], { queryParams: { returnUrl: currentUrl } });
      } else if (error.status === 403) {
        const detail = String(error.error?.detail || '').toLowerCase();
        const isPlanLimitError =
          detail.includes('plan') ||
          detail.includes('upgrade') ||
          detail.includes('subscription');
        if (!isPlanLimitError) {
          router.navigate(['/forbidden']);
        }
      }
      return throwError(() => error);
    })
  );
};
