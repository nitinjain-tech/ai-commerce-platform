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
      }
      // 403 responses are handled inline by components so unsaved forms and context are preserved;
      // route-level RBAC is enforced upfront by roleGuard.
      return throwError(() => error);
    })
  );
};
