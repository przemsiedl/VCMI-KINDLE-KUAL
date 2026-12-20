#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <netinet/in.h>
#include <stdint.h>
#include <sys/socket.h>
#include <string.h>
typedef int (*addr_fn)(int,const struct sockaddr *,socklen_t);
int bind(int fd,const struct sockaddr *a,socklen_t n) {
    addr_fn next=(addr_fn)dlsym(RTLD_NEXT,"bind");
    if (!next) {errno=ENOSYS;return -1;}
    if (a && a->sa_family==AF_INET && n>=sizeof(struct sockaddr_in)) {
        struct sockaddr_in b;
        memcpy(&b,a,sizeof(b));
        b.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        return next(fd,(const struct sockaddr *)&b,sizeof(b));
    }
    if (a && a->sa_family==AF_INET6 && n>=sizeof(struct sockaddr_in6)) {
        struct sockaddr_in6 b;
        memcpy(&b,a,sizeof(b));
        b.sin6_addr=in6addr_loopback;b.sin6_scope_id=0;
        return next(fd,(const struct sockaddr *)&b,sizeof(b));
    }
    return next(fd,a,n);
}
int connect(int fd,const struct sockaddr *a,socklen_t n) {
    addr_fn next=(addr_fn)dlsym(RTLD_NEXT,"connect");
    if (!next) {errno=ENOSYS;return -1;}
    if (a && a->sa_family==AF_INET && n>=sizeof(struct sockaddr_in)) {
        if ((ntohl(((const struct sockaddr_in *)a)->sin_addr.s_addr)>>24)!=127) {errno=EACCES;return -1;}
    }
    if (a && a->sa_family==AF_INET6 && n>=sizeof(struct sockaddr_in6)) {
        const struct in6_addr *ip=&((const struct sockaddr_in6 *)a)->sin6_addr;
        if (!IN6_IS_ADDR_LOOPBACK(ip) && !(IN6_IS_ADDR_V4MAPPED(ip) && ip->s6_addr[12]==127)) {errno=EACCES;return -1;}
    }
    return next(fd,a,n);
}
