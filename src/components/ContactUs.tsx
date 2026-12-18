"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export const ContactUs = () => {
  return (
    <Card>
      <CardHeader>
        <CardTitle asChild>
          <h2>
            <span aria-hidden="true">📞 </span>
            Contact Us
          </h2>
        </CardTitle>
        <CardDescription>Get in touch with us for any queries or feedback.</CardDescription>
      </CardHeader>
      <CardContent>
        <p>
          Email: <a href="mailto:support@wicketwise.com">support@wicketwise.com</a>
        </p>
        <p>Phone: +91 9182736455</p>
        <p>Address: T-12, Shankar Bhawan</p>
      </CardContent>
    </Card>
  );
};
