import { Pipe, PipeTransform } from '@angular/core';
import { environment } from '../../../environments/environment';

@Pipe({
  name: 'mediaUrl',
  standalone: true,
})
export class MediaUrlPipe implements PipeTransform {
  transform(url: string | null | undefined): string {
    if (!url) return '';
    if (environment.apiUrl && (url.startsWith('/uploads') || url.startsWith('/api'))) {
      return `${environment.apiUrl}${url}`;
    }
    return url;
  }
}
